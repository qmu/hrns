//! Parent-selected Lua snapshots for one child. No new child authority.
use super::*;
use sha2::{Digest, Sha256};
use std::{fs::OpenOptions, os::unix::fs::OpenOptionsExt};

impl Supervisor {
    pub fn run_deployed(
        &mut self,
        envelope: Value,
        scope: Option<Value>,
        deployment: Value,
    ) -> Result<Value> {
        let fields = deployment
            .as_object()
            .context("deployment must be an object")?;
        if fields.keys().any(|k| k != "plugins" && k != "preset" && k != "model" && k != "image" && k != "remote") {
            bail!("unknown deployment field");
        }
        let remote = fields.get("remote").map(|name| -> Result<Value> {
            let name = name.as_str().context("remote must be a configured target name")?;
            let target = self.config.ssh.get(name).context("remote target not configured by parent")?;
            if scope.is_none() || fields.contains_key("image") { bail!("SSH deployment requires scope and cannot select a Docker image"); }
            ssh_deployment::validate(target, &self.root)?;
            Ok(target.clone())
        }).transpose()?;
        let model = fields.get("model").map(|model| {
            self.config.with_options(&json!({"model":model})).map(|c| c.model)
        }).transpose()?;
        let image = fields.get("image").map(|value| -> Result<String> {
            let image = value.as_str().context("deployment image must be a string")?;
            if !self.config.docker["images"].as_array().is_some_and(|images| images.contains(value)) {
                bail!("deployment image not configured by parent");
            }
            if scope.is_none() {
                bail!("native Docker deployment requires declared-file scope");
            }
            if self.workspace.executor_stdio || self.workspace.executor_socket.is_some() {
                bail!("native Docker deployment conflicts with configured executor transport");
            }
            let program = std::path::Path::new(self.config.docker["program"].as_str().context("Docker program missing")?);
            if program.starts_with(&self.root) || program.canonicalize()?.starts_with(&self.root) {
                bail!("Docker program must be outside the parent writable workspace");
            }
            Ok(image.to_owned())
        }).transpose()?;
        let preset = match fields.get("preset") {
            Some(value) => value
                .as_str()
                .context("deployment preset must be a string")?,
            None => &self.preset,
        };
        if !matches!(preset, "minimum" | "standard" | "full") {
            bail!("unknown deployment preset");
        }
        let preset = preset.to_owned();
        let plugins = deployment["plugins"]
            .as_array()
            .context("deployment plugins must be an array of source strings")?;
        if plugins.len() > 4 {
            bail!("deployment permits at most four plugins");
        }
        let mut bytes = 0;
        for source in plugins {
            let source = source.as_str().context("plugin source must be a string")?;
            bytes += source.len();
            if bytes > 16384 {
                bail!("deployment plugin sources exceed 16 KiB");
            }
        }
        // Sources are copied into a private, parent-owned directory outside the
        // child's writable workspace. Child Lua uses its existing VM bounds.
        let directory = scoped::Directory::new()?;
        let mut paths = Vec::new();
        let mut receipts = Vec::new();
        for (index, source) in plugins.iter().enumerate() {
            let source = source.as_str().unwrap();
            let path = directory.0.join(format!("plugin-{index}.lua"));
            let mut file = OpenOptions::new()
                .write(true)
                .create_new(true)
                .mode(0o600)
                .open(&path)?;
            file.write_all(source.as_bytes())?;
            paths.push(path);
            receipts.push(json!({"index":index,"bytes":source.len(),"sha256":format!("{:x}",Sha256::digest(source.as_bytes()))}));
        }
        let previous_plugins = std::mem::replace(&mut self.plugins, paths);
        let previous_preset = std::mem::replace(&mut self.preset, preset.clone());
        let previous_extensions = self.extensions.take();
        let previous_model = std::mem::replace(&mut self.deployed_model, model.clone());
        let previous_remote = std::mem::replace(&mut self.deployed_remote, remote);
        let previous_image = std::mem::replace(&mut self.deployed_image, image.clone());
        let result = match scope {
            Some(scope) => self.run_scoped(envelope, scope),
            None => self.run(envelope),
        };
        self.plugins = previous_plugins;
        self.preset = previous_preset;
        self.extensions = previous_extensions;
        self.deployed_model = previous_model;
        self.deployed_image = previous_image;
        self.deployed_remote = previous_remote;
        let mut result = result?;
        result["deployment"] = json!({"preset":preset,"plugins":receipts,
            "requested_model":model.as_ref().unwrap_or(&self.config.model),
            "image":image,"remote":deployment["remote"],
            "source":"parent_selected_snapshot","validation":"not_independently_validated"});
        Ok(result)
    }
}
