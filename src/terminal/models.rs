//! Terminal model and effort picker rendering.
//! `/model` asks for the connection first, then a model that connection runs, then the effort.
use super::*;
use super::connections::ConnectionChoice;
use crate::interactive::connections::{claude_identity, home};

/// The connection chosen in the first `/model` step, kept until the effort is confirmed.
#[derive(Clone)]
pub(super) struct ModelRoute {
    pub(super) choice: ConnectionChoice,
    pub(super) label: String,
    pub(super) current: bool,
}

impl ModelRoute {
    fn provider_and_id(&self) -> (&str, &str) {
        match &self.choice {
            ConnectionChoice::Account(account) => (account.provider.as_str(), account.id.as_str()),
            _ => ("claude-code", "claude-code"),
        }
    }
}

/// Whether a saved account is the connection this session uses now.
pub(super) fn account_active(account: &crate::controller::connections::Account, selected: &str, model: &str) -> bool {
    if selected == "legacy" {
        (account.id == "legacy" && !model.starts_with("claude-"))
            || (account.id == "legacy-api" && model.starts_with("claude-"))
    } else {
        account.id == selected
    }
}

impl Tui {
    pub(super) fn choose_model(&mut self, selection: &str) -> Result<()> {
        for notice in self.conversation.choose_model(selection, &mut self.pending_connection)? {
            push(&mut self.log, notice);
        }
        Ok(())
    }

    /// A run whose connection is fixed by a fixture, a parent or a custom endpoint has nothing to pick.
    pub(super) fn model_connection_fixed(&self) -> bool {
        let config = &self.conversation.config;
        self.conversation.args.fixture.is_some() || config.broker_socket.is_some()
            || config.base_url_explicit || config.fixed_native_broker_policy()
    }

    /// First `/model` step. Falls back to the model list when no connection can be listed.
    pub(super) fn open_model_routes(&mut self) -> Result<bool> {
        let home = home()?;
        let selected = crate::interactive::connections::connection_id(&self.conversation.config, &home)?;
        let model = self.conversation.config.model.clone();
        let mut routes = Vec::new();
        for account in crate::controller::connections::accounts(&home)? {
            let current = account_active(&account, &selected, &model);
            let label = format!("{}{}", account.label,
                if account.provider == "anthropic" { format!(" · {}", account.id) } else { String::new() });
            routes.push(ModelRoute { choice: ConnectionChoice::Account(account), label, current });
        }
        if let Some(identity) = claude_identity() {
            routes.push(ModelRoute { choice: ConnectionChoice::Claude, label: format!("Claude Code · {identity}"), current: selected == "claude-code" });
        }
        if routes.is_empty() { return Ok(false); }
        self.show_model_routes(routes);
        Ok(true)
    }

    pub(super) fn show_model_routes(&mut self, routes: Vec<ModelRoute>) {
        let names = routes.iter().map(|route| format!("{}{}{}", route.label,
            match &route.choice {
                ConnectionChoice::Account(account) if account.reauthentication_required => "（再ログインが必要）",
                _ => "",
            }, if route.current { "（現在）" } else { "" })).collect();
        let selected = routes.iter().position(|route| route.current).unwrap_or(0);
        self.model_routes = Some((SessionView { names, selected }, routes));
        self.model_route = None;
        self.dirty = true;
    }

    pub(super) fn model_routes_event(&mut self, event: Event) -> Result<()> {
        let Some((view, routes)) = &mut self.model_routes else { return Ok(()) };
        let Event::Key(key) = event else { return Ok(()) };
        if key.kind == KeyEventKind::Release { return Ok(()); }
        match key.code {
            KeyCode::Esc => self.model_routes = None,
            KeyCode::Up => view.selected = view.selected.saturating_sub(1),
            KeyCode::Down => view.selected = (view.selected + 1).min(view.names.len() - 1),
            KeyCode::Enter => {
                let route = routes[view.selected].clone();
                if let ConnectionChoice::Account(account) = &route.choice && account.reauthentication_required {
                    self.model_routes = None;
                    push(&mut self.log, "この接続は再ログインが必要です。/login から認証し直してから /model で選んでください。");
                    return Ok(());
                }
                let (provider, id) = route.provider_and_id();
                let mut names = self.conversation.route_model_names(provider, id);
                let current = route.current.then(|| names.iter().position(|name| *name == self.conversation.config.model)).flatten();
                if matches!(route.choice, ConnectionChoice::Account(_)) { names.push(String::new()); }
                self.model_view = Some(SessionView { selected: current.unwrap_or(0), names });
                self.model_route = Some(route);
            }
            _ => {}
        }
        self.dirty = true;
        Ok(())
    }

    fn close_model_pickers(&mut self) {
        self.model_view = None;
        self.model_routes = None;
        self.model_route = None;
    }

    pub(super) fn select_effort(&mut self, model: String) {
        let (names, verified) = self.conversation.efforts(&model);
        let selected = names.iter().position(|level| level == self.conversation.current_effort()).unwrap_or(0);
        self.effort_view = Some((model, SessionView {names, selected}, verified));
    }

    /// Applies `model:effort` on the connection chosen in the first step, switching to it if needed.
    fn choose_routed_model(&mut self, route: ModelRoute, selection: &str) -> Result<()> {
        if route.current { return self.choose_model(selection); }
        match route.choice {
            ConnectionChoice::Account(account) => {
                self.pending_connection = Some(account.id);
                let result = self.choose_model(selection);
                self.pending_connection = None;
                result
            }
            ConnectionChoice::Claude => {
                let model = selection.rsplit_once(':').filter(|(_, level)| crate::effort::valid(level))
                    .map_or(selection, |(model, _)| model);
                if !model.starts_with("claude-") { bail!("Claude Code の接続では Claude のモデルを選んでください。"); }
                crate::controller::connections::select_claude(&home()?)?;
                for notice in self.conversation.activate_connection("claude-code", model) { push(&mut self.log, notice); }
                self.choose_model(selection)
            }
            _ => Ok(()),
        }
    }

    pub(super) fn effort_event(&mut self, event:Event)->Result<()> {
        let Some((model,view,_))=&mut self.effort_view else {return Ok(())};
        if let Event::Key(key)=event && key.kind!=KeyEventKind::Release {
            match key.code {
                KeyCode::Up=>view.selected=view.selected.saturating_sub(1),
                KeyCode::Down=>view.selected=(view.selected+1).min(view.names.len()-1),
                KeyCode::Esc=>{
                    if self.model_view.is_none() {self.input=Input::new(format!("/model {model}"));}
                    self.effort_view=None;
                }
                KeyCode::Enter=>{
                    let selection=format!("{model}:{}",view.names[view.selected]);
                    self.effort_view=None;
                    let result = match self.model_route.take() {
                        Some(route) => self.choose_routed_model(route, &selection),
                        None => self.choose_model(&selection),
                    };
                    self.close_model_pickers();
                    if let Err(error) = result { push(&mut self.log,error.to_string()); }
                }
                _=>{}
            }
        }
        self.dirty = true;
        Ok(())
    }

    pub(super) fn model_event(&mut self, next_event: Event) -> Result<()> {
        let Some(view) = &mut self.model_view else { return Ok(()) };
        if let Event::Key(key) = &next_event && key.kind != KeyEventKind::Release {
            match key.code {
                // With a connection step, Esc goes back to the connection list.
                KeyCode::Esc => { self.model_view=None; self.model_route=None; },
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down => view.selected = (view.selected + 1).min(view.names.len() - 1),
                KeyCode::Enter => {
                    if view.names[view.selected].is_empty() {
                        if let Some(ModelRoute { choice: ConnectionChoice::Account(account), current: false, .. }) = &self.model_route {
                            self.pending_connection = Some(account.id.clone());
                            push(&mut self.log, "選んだ接続に使うモデル名を /model 名前 で入力してください。");
                        }
                        self.input=Input::new("/model ".into());
                        self.close_model_pickers();
                        return Ok(());
                    }
                    let selected = view.names[view.selected].clone();
                    self.select_effort(selected);

                }
                _ => {},
            }
        }
        self.dirty = true;
        Ok(())
    }

}
