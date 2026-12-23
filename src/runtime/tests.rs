use super::*;

#[test]
fn measured_builtin_requests_fit_resolved_plugin_budgets() {
    use crate::forms::{BudgetUsage, ContributionKind, MeasuredBudgets};

    let mut cases: Vec<&[&str]> = vec![
        &["--preset", "minimum"],
        &["--preset", "minimum", "--no-exec"],
    ];
    if cfg!(feature = "standard") {
        cases.extend([
            &["--preset", "standard"][..],
            &["--preset", "standard", "--task", "task.json"],
            &["--preset", "standard", "--read-only", "--task", "task.json"],
            &["--preset", "standard", "--read-only"],
            &["--preset", "standard", "--no-exec"],
            &["--preset", "standard", "--no-exec", "--task", "task.json"],
            &["--preset", "standard", "--extensions", "standard"],
        ]);
    }
    if cfg!(feature = "full") {
        cases.push(&["--preset", "full"]);
        cases.push(&["--preset", "full", "--task", "task.json"]);
        cases.push(&["--preset", "full", "--no-exec"]);
    }
    for argv in cases {
        let args = Args::parse_from(argv.iter().copied().map(str::to_owned)).unwrap().unwrap();
        let config = Config::default();
        let input = forms::legacy::resolution_input(&args, &config, &HostServices::new());
        let (plan, catalogue) = forms::resolver::resolve(
            &input, &forms::builtin::runtime_plugins(), &forms::builtin::builtin_profiles(),
        ).unwrap();
        let lua = Lua::new();
        let host = lua.create_table().unwrap();
        host.set("array", lua.create_function(|lua, array: Table| {
            array.set_metatable(Some(lua.array_metatable()))?;
            Ok(array)
        }).unwrap()).unwrap();
        host.set("authority", lua.create_function(|lua, ()| lua.to_value(&json!({"access":"hermetic"}))).unwrap()).unwrap();
        host.set("config", lua.to_value(&config.to_json()).unwrap()).unwrap();
        host.set("allow_exec", args.allow_exec && !args.read_only).unwrap();
        host.set("read_only", args.read_only).unwrap();
        host.set("task_mode", args.task.is_some()).unwrap();
        #[cfg(feature = "standard")]
        host.set("extensions", args.selected_extensions()).unwrap();
        host.set("root", ".").unwrap();
        host.set("os", std::env::consts::OS).unwrap();
        lua.globals().set("host", host).unwrap();
        load_harness(&lua, &args, &config, None, &plan).unwrap();

        let tools: Table = lua.load("return hrns.schemas()").eval().unwrap();
        let tools: Vec<Value> = lua.from_value(mlua::Value::Table(tools)).unwrap();
        let prompts: Table = lua.load("return hrns.prompts").eval().unwrap();
        let mut measured = MeasuredBudgets::default();
        let mut by_plugin = std::collections::BTreeMap::<_, Vec<_>>::new();
        let owner = |kind, name: &str| {
            catalogue.contributions.values().find(|(_, item)| {
                item.kind == kind && item.public_name == name
            }).unwrap_or_else(|| panic!("{argv:?}: no owner for {name}")).0.clone()
        };
        for schema in &tools {
            let plugin = owner(ContributionKind::Tool, schema["function"]["name"].as_str().unwrap());
            by_plugin.entry(plugin).or_default().push(schema);
        }
        for (plugin, schemas) in by_plugin {
            measured.per_plugin.insert(plugin, BudgetUsage {
                eager_tools: schemas.len(),
                eager_tool_bytes: serde_json::to_vec(&schemas).unwrap().len(),
                ..Default::default()
            });
        }
        for pair in prompts.pairs::<String, String>() {
            let (name, prompt) = pair.unwrap();
            let plugin = owner(ContributionKind::Prompt, &name);
            measured.per_plugin.entry(plugin).or_default().prompt_bytes += prompt.len();
        }
        measured.request = BudgetUsage {
            eager_tools: tools.len(),
            eager_tool_bytes: serde_json::to_vec(&tools).unwrap().len(),
            ..Default::default()
        };
        let core_prompt: String = lua.load("return hrns.system_prompt(false)").eval().unwrap();
        let plugin_prompt_bytes: usize = measured.per_plugin.values().map(|usage| {
            if usage.prompt_bytes > 0 { usage.prompt_bytes + 1 } else { 0 }
        }).sum();
        measured.request.prompt_bytes = core_prompt.len();
        measured.per_plugin.entry("core".into()).or_default().prompt_bytes = core_prompt.len() - plugin_prompt_bytes;
        forms::resolver::verify_budgets(&plan, &measured).unwrap_or_else(|error| {
            panic!("{argv:?}: {error}; {measured:?}")
        });
    }
}

#[test]
fn standalone_verify_checks_every_changed_rust_file() {
    let lua = Lua::new();
    lua.load(r#"
        files = {}
        host = {file_receipt=function(path)
          if not files[path] then error('unavailable receipt') end
          return {path=path,sha256=files[path],bytes=#files[path]}
        end}
        hrns = {hooks={}, decode=function(v) return v end}
        function hrns.on(name, fn)
          hrns.hooks[name] = hrns.hooks[name] or {}
          table.insert(hrns.hooks[name], fn)
        end
    "#).exec().unwrap();
    load_command_helpers(&lua);
    let tools = include_str!("../../lua/tools.lua");
    lua.load(tools.split("-- Optional source verification").next().unwrap()).exec().unwrap();
    lua.load(include_str!("../../lua/verify.lua")).exec().unwrap();
    lua.load(r#"
        local a, b, ignored = 'src/foo/a.rs', 'src/foo/b.rs', 'src/bar/unchanged.rs'
        local function emit(state, name, arguments, result)
          for _, fn in ipairs(hrns.hooks.tool_end) do
            fn({name=name, arguments=arguments, result=result}, state)
          end
        end
        local function check(state, module)
          emit(state, 'exec', {argv={'cargo','test',module}}, 'exit_code=0 timed_out=false')
          return state.rust_edited[module]
        end
        local state = {id='direct'}
        files[a], files[b] = 'a', 'b'
        emit(state, 'write', {path=a})
        emit(state, 'edit', {path=b})
        files[a] = 'changed externally'
        assert(check(state, 'foo') == 'unchecked', 'a later receipt hid the first file')
        files[a] = 'a'
        assert(check(state, 'foo') == 'checked')
        files[a] = nil
        assert(check(state, 'foo') == 'unchecked', 'receipt failure retained checked status')

        state = {id='batch'}
        files[a] = 'a'
        emit(state, 'edit_many', {changes={{path=a},{path=b},{path=ignored}}}, {changed_paths={a,b}})
        assert(state.rust_edited and state.rust_edited.bar == nil, 'batch did not track its actual changed paths')
        files[a] = 'changed externally'
        assert(check(state, 'foo') == 'unchecked')
        files[a] = 'a'
        assert(check(state, 'foo') == 'checked')

        state = {id='overflow'}
        for i = 1, 33 do
          local path = 'src/foo/file' .. i .. '.rs'
          files[path] = 'current'
          emit(state, 'write', {path=path})
        end
        assert(check(state, 'foo') == 'unchecked', 'receipt overflow certified the module')
    "#).exec().unwrap();
}

#[test]
fn live_loader_executes_registry_modules_in_plan_order() {
    use crate::forms::{Activation, ModuleRef, ModuleSource, builtin};

    let mut registry = builtin::builtin_plugins();
    let mut marker = registry.iter().find(|plugin| plugin.id == "model").unwrap().clone();
    marker.id = "test_marker".into();
    marker.modules = vec![ModuleRef {
        name: "test_marker".into(),
        source: ModuleSource::Builtin("assert(hrns.tools.read)"),
    }];
    marker.activation = Activation::Always;
    marker.contributions.clear();
    marker.after = vec!["tools".into()];

    registry.push(marker);
    let lua = Lua::new();
    lua.load("host = {config = {}, array = function(value) return value end}").exec().unwrap();
    let args = Args::parse_from(["--preset", "minimum"].into_iter().map(str::to_owned))
        .unwrap().unwrap();
    let config = Config::default();
    let input = forms::legacy::resolution_input(&args, &config, &HostServices::new());
    let plan = resolve_harness(&input, &registry).unwrap();
    load_harness(&lua, &args, &config, None, &plan).unwrap();
    let record: Vec<String> = lua.load("return hrns._load_record").eval().unwrap();
    assert_eq!(record, ["core", "model", "tools", "test_marker"]);
}

#[cfg(feature = "full")]
#[test]
fn live_loader_checks_registration_after_verified_plugins() {
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let path = directory.0.join("verified.lua");
    let args = Args::parse_from([
        "--preset", "full", "--extensions", "broker", "--append-system-prompt", "Capture.",
    ].into_iter().map(str::to_owned)).unwrap().unwrap();
    let config = Config { docker: json!({"browser": {}}), ..Config::default() };
    let services = HostServices::from(["secret".into(), "operator-flow".into()]);
    let mut input = forms::legacy::resolution_input(&args, &config, &services);
    let flow = serde_json::to_string(&crate::web::initial_flow()).unwrap();
    let lua = Lua::new();
    lua.load(r#"host = {allow_exec = true,
        take_notes = function() return {} end, array = function(value) return value end}"#)
        .exec().unwrap();
    let host: Table = lua.globals().get("host").unwrap();
    host.set("config", lua.to_value(&config.to_json()).unwrap()).unwrap();
    let label = path.display().to_string();
    std::fs::write(&path, r#"-- hrns-plugin: adds
        assert(hrns.tools.broker_http)
        assert(hrns.prompts["~append_system_prompt"] == "Capture.")
        hrns.tools.browser_run = { verified = true }
        hrns.flow = { definition = {}, load = function() error("flow was overwritten") end }"#).unwrap();
    let code = read_bounded(&path, 256 * 1024).unwrap();
    std::fs::remove_file(&path).unwrap();
    input.verified_external_plugins.push(forms::legacy::external_plugin(
        "verified-test".into(),
        Origin::ExplicitCliPlugin { path: label.clone() },
        ModuleRef {
            name: format!("plugin:{label}"),
            source: ModuleSource::Verified { label: label.clone(), code: code.into() },
        },
    ));
    let plan = resolve_harness(&input, &forms::builtin::builtin_plugins()).unwrap();
    assert!(plan.execution_steps.iter().any(|step| {
        matches!(step.action, LoadAction::BrowserRecipe(_))
            && step.condition == Some(LoadCondition::BrowserToolAbsent)
    }));
    load_harness(&lua, &args, &config, Some(&flow), &plan).unwrap();
    let record: Vec<String> = lua.load("return hrns._load_record").eval().unwrap();
    assert_eq!(record, [
        "core", "model", "tools", "broker", "steer", "append_system_prompt", &format!("plugin:{label}"),
    ]);
    assert!(lua.load("return hrns.tools.browser_run.verified").eval::<bool>().unwrap());
}

fn load_test_policy(lua: &Lua, preset: &str) {
    let profiles = forms::builtin::builtin_profiles();
    let chain = forms::resolver::profile_chain(preset, &profiles).unwrap();
    let (policies, _) = forms::policy_modules::resolve(&chain, false);
    install_turn_policy(lua, policies).unwrap();
    lua.load("if hrns then hrns.policy = host.policy end").exec().unwrap();
}

/// The `h.argv_name` and `h.shell_script` text of core.lua, for fixtures with a stub `hrns`.
fn command_helpers() -> String {
    let core = include_str!("../../lua/core.lua");
    let from = core.find("function h.argv_name").expect("helpers in core.lua");
    let to = from + core[from..].find("function h.shell_script").expect("helpers in core.lua");
    let end = to + core[to..].find("\nend\n").expect("helpers in core.lua") + 5;
    core[from..end].to_owned()
}

fn load_command_helpers(lua: &Lua) {
    lua.load(format!("local h = hrns\n{}", command_helpers())).exec().unwrap();
}

fn load_input_helpers(lua: &Lua) {
    let host = lua.globals().get("host").unwrap();
    crate::turn_input::register_user_text(lua, &host).unwrap();
    let core = include_str!("../../lua/core.lua");
    let from = core.find("function h.user_text").unwrap();
    let to = core.find("function h.run(prompt").unwrap();
    lua.load(format!("local h = hrns\n{}", &core[from..to])).exec().unwrap();
}

#[cfg(test)]
mod handoff_tests {
    use super::*;

    #[cfg(feature = "standard")]
    #[test]
    fn signed_history_at_context_limit_currently_stops_and_explicit_compact_needs_retention() {
        let lua = Lua::new();
        lua.load(r#"
          host={}
          hrns={config={context_bytes=8192,automatic_native_compaction=false}}
        "#).exec().unwrap();
        crate::runtime::tests::load_input_helpers(&lua);
        lua.load(include_str!("../../lua/compaction.lua")).exec().unwrap();
        let reproduced: bool = lua.load(r#"
          local state={messages={
            {role='system',content='rules'},
            {role='user',content='go'},
            {role='assistant',_hrns_responses_output={{
              _hrns_anthropic_block={block={type='thinking',signature='opaque'}}}}},
          }}
          local ok, stop=pcall(hrns.auto_compact,state,4096)
          assert(not ok and type(stop)=='table'
            and stop.reason_code=='native_memory_transition_required')
          local explicit, failure=pcall(hrns.compact,state,4096,{explicit=true})
          assert(not explicit and tostring(failure):find('recoverable_compaction=true',1,true))
          return true
        "#).eval().unwrap();
        assert!(reproduced);
    }

    #[cfg(feature = "full")]
    #[test]
    fn decision_requires_one_exact_option_and_preserves_explicit_fallback() {
        let lua=Lua::new();
        lua.load(r#"
          hrns={config={context_bytes=8192},truncate=function(s,n) return s:sub(1,n) end}
          host={complete=function() return {message={content=reply},tokens=1} end}
        "#).exec().unwrap();
        crate::runtime::tests::load_input_helpers(&lua);
        lua.load(include_str!("../../lua/decide.lua")).exec().unwrap();
        let result:bool=lua.load(r#"
          local spec={question='Review',evidence='bounded',options={{id='accept'},{id='revise'}}}
          for _,text in ipairs({'accept',' accept\n'}) do
            reply=text;local choice,record=hrns.decide(spec)
            assert(choice=='accept' and record.chosen=='accept')
          end
          for _,text in ipairs({'not accept; revise','accept revise','accept.','','other'}) do
            reply=text;local choice,record=hrns.decide(spec)
            assert(choice==nil and record.chosen==nil)
            spec.fallback='revise';choice,record=hrns.decide(spec)
            assert(choice=='revise' and record.chosen==nil);spec.fallback=nil
          end
          return true
        "#).eval().unwrap();
        assert!(result);
    }

    #[cfg(feature = "full")]
    #[test]
    fn decision_feedback_is_opt_in_bounded_and_not_a_second_call() {
        let lua=Lua::new();
        lua.load(r#"
          calls=0
          hrns={config={context_bytes=8192},truncate=function(s,n) return s:sub(1,n) end}
          host={complete=function(request)
            calls=calls+1; captured=request
            return {message={content=reply},tokens=1}
          end}
        "#).exec().unwrap();
        crate::runtime::tests::load_input_helpers(&lua);
        lua.load(include_str!("../../lua/decide.lua")).exec().unwrap();
        let result:bool=lua.load(r#"
          local spec={question='Review',options={{id='accept'},{id='revise'}},feedback_bytes=32}
          reply='revise\nsrc/cache.rs: wrong eviction'
          local choice,record=hrns.decide(spec)
          assert(choice=='revise' and record.feedback=='src/cache.rs: wrong eviction' and calls==1)
          assert(captured.messages[1].content:find('32 UTF-8 bytes',1,true))
          for _,text in ipairs({'accept','revise\n','accept revise\nwrong','accept\n'..string.rep('x',33),' accept\nreason','revise.\nreason'}) do
            reply=text;local before=calls
            choice,record=hrns.decide(spec)
            -- Whole-reply boundary whitespace is allowed, just as in the default mode.
            if text==' accept\nreason' then assert(choice=='accept')
            else assert(choice==nil and record.feedback==nil) end
            assert(calls==before+1)
          end
          reply='accept\n雪';spec.feedback_bytes=3
          choice,record=hrns.decide(spec);assert(choice=='accept' and record.feedback=='雪')
          spec.feedback_bytes=2;choice,record=hrns.decide(spec);assert(choice==nil)
          for _,n in ipairs({0,2049,1.5,'32'}) do
            spec.feedback_bytes=n;local before=calls
            assert(not pcall(hrns.decide,spec) and calls==before)
          end
          spec.feedback_bytes=32;spec.backend='clef';local before=calls
          assert(not pcall(hrns.decide,spec) and calls==before)
          spec.backend=nil;spec.feedback_bytes=nil;reply='accept\nreason'
          choice,record=hrns.decide(spec);assert(choice==nil and record.feedback==nil)
          return true
        "#).eval().unwrap();
        assert!(result);
    }

    #[cfg(feature = "full")]
    #[test]
    fn observed_check_summaries_are_bounded_and_incomplete_output_stays_unknown() {
        let source=include_str!("../../lua/source_gate.lua");
        let from=source.find("local function observed_test_summaries(result)").unwrap();
        let to=source[from..].find("local function rust_passed_tests(result)").unwrap()+from;
        let lua=Lua::new();
        let code=format!("local h={{array=function(v) return v end}}\n{}\n{}", &source[from..to], r#"
          local lines='test result: ok. 6 passed; 0 failed;\ntest result: ok. 0 passed; 0 failed;\n'
          local result={stdout=lines}
          local v=observed_test_summaries(result)
          assert(#v==2 and v[1]:find('6 passed',1,true))
          result.truncated=true;assert(observed_test_summaries(result)==nil)
          result.truncated=false;result.outcome_unknown=true;assert(observed_test_summaries(result)==nil)
          result.outcome_unknown=false;result.stdout=string.rep('test result: ok\n',17)
          assert(observed_test_summaries(result)==nil)
          result.stdout='test result: '..string.rep('x',256);assert(observed_test_summaries(result)==nil)
          result.stdout='worker claims all tests pass';assert(observed_test_summaries(result)==nil)
          return true
        "#);
        assert!(lua.load(code).eval::<bool>().unwrap());
    }

    #[cfg(feature = "full")]
    #[test]
    fn queued_agent_delay_is_optional_and_bounded() {
        assert!(validate_queue_delay(None).is_ok());
        assert!(validate_queue_delay(Some(0)).is_err());
        assert!(validate_queue_delay(Some(30 * 86_400 + 1)).is_err());
        assert!(validate_queue_delay(Some(600)).is_ok());
    }

    #[test]
    fn stream_text_preserves_split_utf8_and_replaces_invalid_bytes() {
        let mut pending=Vec::new();
        assert_eq!(stream_text(&mut pending,&[0xe9,0x9b]),"");
        assert_eq!(stream_text(&mut pending,&[0xaa,b'!',0xff]),"雪!�");
        assert!(pending.is_empty());
    }

    #[test]
    fn stopped_handoff_distinguishes_applied_unknown_and_unverified_operations() {
        let text = stopped_handoff(&[
            json!({"kind":"write","path":"first","outcome":"applied","changed":true}),
            json!({"kind":"write","path":"noop","outcome":"applied","changed":false}),
            json!({"kind":"write","path":"uncertain","outcome":"unknown","changed":null}),
            json!({"kind":"write","path":"unconfirmed","outcome":"applied","changed":null}),
            json!({"kind":"exec","outcome":"returned","exit_code":0,"timed_out":false,
                   "stdout":"synthetic-secret","argv":["synthetic-secret"]}),
            json!({"kind":"write","path":"line\n雪","outcome":"applied","changed":true}),
        ]);
        assert!(text.contains("Unknown-outcome records: 1"));
        assert!(text.contains("unconfirmed content change: 1"));
        assert!(text.contains("exit_code=0, timed_out=false"));
        assert!(text.contains("No returned command followed"));
        assert!(text.contains("\"first\""));
        assert!(text.contains(&serde_json::to_string("line\n雪").unwrap()));
        assert!(!text.contains("\"noop\"") && !text.contains("\"uncertain\""));
        assert!(!text.contains("\"unconfirmed\""));
        assert!(!text.contains("synthetic-secret"));
        assert!(text.contains("not certified"));
    }

    #[test]
    fn stopped_handoff_bounds_long_unicode_path_lists_without_cutting_paths() {
        let effects: Vec<_> = (0..64)
            .map(|i| {
                json!({"kind":"write","outcome":"applied",
            "changed":true,"path":format!("{i}/{}", "雪".repeat(80))})
            })
            .collect();
        let text = stopped_handoff(&effects);
        assert!(text.len() <= 4096);
        assert!(text.contains("additional paths omitted"));
        assert!(text.ends_with("before accepting or continuing."));
        assert!(stopped_handoff(&[]).contains("none."));
    }
}

#[cfg(all(test,feature="full"))]
mod queued_pipeline_tests {
    use super::*;
    use sha2::{Digest,Sha256};

    #[test]
    fn unavailable_delegate_exec_rejects_before_saving_state() {
        let lua=Lua::new();
        let (description,error,saves):(String,String,i64)=lua.load(format!(r#"
            host={{delegate_exec_available=false}}
            saved=0
            hrns={{policy={{}},config={{max_subagents=0}},delegate=function() error('child started') end,
              object=function(value) return {{type='object',properties=value}} end,
              array=function(value) return value end,
              save=function() saved=saved+1 end}}
            function hrns.tool(definition) selected=definition end
            function hrns.prompt() end
            {module}
            local ok,err=pcall(selected.run,{{objective='edit',exec=true}},{{depth=0,state={{}}}})
            assert(not ok)
            assert(selected.parameters.properties.exec.enum[1]==false)
            return selected.description,tostring(err),saved
        "#,module=include_str!("../../lua/subagent.lua"))).eval().unwrap();
        assert!(description.contains("exec=true is unavailable"));
        assert!(error.contains("delegated exec unavailable"));
        assert_eq!(saves,0);
    }

    #[test]
    fn available_delegate_exec_remains_in_tool_schema() {
        let lua=Lua::new();
        let description:String=lua.load(format!(r#"
            host={{delegate_exec_available=true}}
            hrns={{policy={{}},config={{max_subagents=0}},delegate=function() end,
              object=function(value) return {{type='object',properties=value}} end,
              array=function(value) return value end}}
            function hrns.tool(definition) selected=definition end
            function hrns.prompt() end
            {module}
            assert(selected.parameters.properties.exec.type=='boolean')
            assert(selected.parameters.properties.exec.enum==nil)
            return selected.description
        "#,module=include_str!("../../lua/subagent.lua"))).eval().unwrap();
        assert!(description.contains("exec=true is available"));
    }

    #[test]
    fn configured_docker_delegate_uses_scoped_parent_grant() {
        let lua=Lua::new();
        let value:mlua::Value=lua.load(format!(r#"
            local image='sha256:'..string.rep('a',64)
            local calls=0
            local saved=0
            local requests=8
            local tokens=20000
            host={{preset='full',coding_agent=true,allow_exec=true,read_only=false,external_exec=false,
              delegate_exec_available=false,
              budget_status=function() return {{requests_remaining=requests,
                  token_threshold_remaining=tokens}} end}}
            hrns={{policy={{full_delegation=true}},tools={{}},config={{max_subagents=2,max_requests=8,max_total_tokens=20000,
                docker={{images={{image}}}}}},
              delegate=function(envelope,scope,deployment)
                calls=calls+1
                return {{envelope=envelope,scope=scope,deployment=deployment}}
              end,
              object=function(value,required) return {{type='object',properties=value,required=required}} end,
              array=function(value) return value end,
              save=function() saved=saved+1 end}}
            function hrns.tool(definition) hrns.tools[definition.name]=definition end
            function hrns.prompt() end
            {module}
            assert(hrns.tools.delegate_docker ~= nil)
            assert(hrns.tools.delegate.parameters.properties.exec.enum[1] == false)
            assert(hrns.tools.delegate_docker.parameters.properties.max_total_tokens.minimum == 4000)
            assert(hrns.tools.delegate_docker.parameters.properties.max_requests.minimum == 2)
            local ctx={{depth=0,state={{}}}}
            local bad=pcall(hrns.tools.delegate_docker.run,{{objective='edit',image='sha256:'..string.rep('b',64),
                inputs={{}},outputs={{}}}},ctx)
            local too_small=pcall(hrns.tools.delegate_docker.run,{{objective='edit',image=image,
                inputs={{}},outputs={{}},max_total_tokens=1500}},ctx)
            local one_request=pcall(hrns.tools.delegate_docker.run,{{objective='edit',image=image,
                inputs={{}},outputs={{}},max_requests=1}},ctx)
            requests=1
            local parent_short=pcall(hrns.tools.delegate_docker.run,{{objective='edit',image=image,
                inputs={{}},outputs={{}}}},ctx)
            requests=8;tokens=3999
            local tokens_short=pcall(hrns.tools.delegate_docker.run,{{objective='edit',image=image,
                inputs={{}},outputs={{}}}},ctx)
            tokens=20000
            local value=hrns.tools.delegate_docker.run({{objective='edit',image=image,
                inputs={{{{from='src/main.rs',to='src/main.rs'}}}},
                outputs={{{{from='src/main.rs',to='src/main.rs'}}}}}},ctx)
            return {{bad=bad,too_small=too_small,one_request=one_request,
                parent_short=parent_short,tokens_short=tokens_short,calls=calls,saved=saved,
                executor=value.envelope.capabilities.exec,
                image=value.deployment.image,plugins=#value.deployment.plugins,
                input=value.scope.inputs[1].from,output=value.scope.outputs[1].to}}
        "#,module=include_str!("../../lua/subagent.lua"))).eval().unwrap();
        let result:serde_json::Value=lua.from_value(value).unwrap();
        assert_eq!(result["bad"],false);
        assert_eq!(result["too_small"],false);
        assert_eq!(result["one_request"],false);
        assert_eq!(result["parent_short"],false);
        assert_eq!(result["tokens_short"],false);
        assert_eq!(result["calls"],1);
        assert_eq!(result["saved"],1);
        assert_eq!(result["executor"],true);
        assert_eq!(result["plugins"],0);
        assert_eq!(result["input"],"src/main.rs");
        assert_eq!(result["output"],"src/main.rs");
        assert!(result["image"].as_str().unwrap().starts_with("sha256:"));
    }

    #[test]
    fn docker_delegate_is_absent_without_parent_image_or_authority() {
        let lua=Lua::new();
        let absent:bool=lua.load(format!(r#"
            host={{preset='full',coding_agent=true,allow_exec=true,read_only=false,external_exec=false,
              delegate_exec_available=false}}
            hrns={{policy={{full_delegation=true}},tools={{}},config={{max_subagents=2,docker={{images={{}}}}}},delegate=function() end,
              object=function(value) return {{properties=value}} end,
              array=function(value) return value end}}
            function hrns.tool(definition) hrns.tools[definition.name]=definition end
            function hrns.prompt() end
            {module}
            return hrns.tools.delegate_docker == nil
        "#,module=include_str!("../../lua/subagent.lua"))).eval().unwrap();
        assert!(absent);
    }

    #[test]
    fn exec_tool_exposes_preflight_no_effect_to_child_model() {
        let lua=Lua::new();
        let output:String=lua.load(format!(r#"
            host={{allow_exec=true,read_only=false,preset='minimum'}}
            function host.exec(argv)
              assert(argv[1]=='/bin/sh' and argv[2]=='-c' and argv[3]=='/bin/true')
              return {{exit_code=125,stdout='',stderr='command not started',
                timed_out=false,truncated=false,preflight_no_effect=true}}
            end
            hrns={{policy={{}},config={{tool_output_bytes=1024,command_timeout_secs=60}}}}
            function hrns.array(value) return value end
            function hrns.object(value) return value end
            function hrns.on() end
            function hrns.tool(definition) if definition.name=='exec' then run_exec=definition.run end end
            function hrns.exec_argv(a) return a.argv end
            {tools}
            return run_exec({{command='/bin/true'}})
        "#,tools=include_str!("../../lua/tools.lua"))).eval().unwrap();
        assert!(output.starts_with("exit_code=125 timed_out=false truncated=false preflight_no_effect=true"));
        assert!(output.contains("command not started"));
    }

    #[test]
    fn pipeline_distinguishes_returned_child_failure_from_unknown_delegation() {
        let lua=Lua::new();
        lua.globals().set("text_sha256",lua.create_function(|_,text:String| {
            use sha2::{Digest,Sha256};
            Ok(format!("{:x}",Sha256::digest(text.as_bytes())))
        }).unwrap()).unwrap();
        lua.globals().set("json_encode",lua.create_function(|lua,value:mlua::Value| {
            let json:serde_json::Value=lua.from_value(value)?;
            serde_json::to_string(&json).map_err(mlua::Error::external)
        }).unwrap()).unwrap();
        lua.globals().set("json_decode",lua.create_function(|lua,text:String| {
            let json:serde_json::Value=serde_json::from_str(&text).map_err(mlua::Error::external)?;
            lua.to_value(&json)
        }).unwrap()).unwrap();
        let result:mlua::Value=lua.load(format!(r#"
            host={{read_only=false,allow_exec=true,external_exec=false,text_sha256=text_sha256}}
            function host.read() error('not found') end
            function host.write(_,value) saved=value end
            function host.budget_status() return {{}} end
            function host.workspace_owner() return {{kind='fixture'}} end
            function host.pipeline_policy() return 'fixture' end
            hrns={{config={{max_subagents=4,elastic={{models={{}}}},docker={{images={{'fixture'}}}}}}}}
            hrns.delegate=function() end
            function hrns.array(value) return value or {{}} end
            function hrns.object(value) return value end
            function hrns.encode(value) return json_encode(value) end
            function hrns.decode(value) return json_decode(value) end
            function hrns.truncate(value) return value end
            function hrns.save() end
            function hrns.emit() end
            function hrns.tool() end
            {pipeline}
            local spec={{id='one',output_prefix='runs',steps={{{{
              id='step',objective='Run the declared command',image='fixture',plugins={{}}
            }}}}}}
            hrns.delegate=function()
              return {{result={{status='partial',handoff='Docker preflight failed',summary='command not started'}},
                artifacts_complete=false,artifacts={{}}}}
            end
            local returned=hrns.run_pipeline(spec,{{state={{id='first'}},depth=0}})
            hrns.delegate=function() error('effect uncertain') end
            local unknown=hrns.run_pipeline(spec,{{state={{id='second'}},depth=0}})
            return {{returned={{status=returned.status,step=returned.steps[1].status}},
              unknown={{status=unknown.status,step=unknown.steps[1].status}}}}
        "# ,pipeline=include_str!("../../lua/pipeline.lua"))).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result["returned"],json!({"status":"failed","step":"partial"}));
        assert_eq!(result["unknown"],json!({"status":"failed","step":"unknown"}));
    }

    #[test]
    fn queued_pipeline_rechecks_the_plugin_bytes_it_actually_reads() {
        let lua=Lua::new();
        let host=lua.create_table().unwrap();
        host.set("read_only",false).unwrap();
        host.set("allow_exec",false).unwrap();
        host.set("external_exec",false).unwrap();
        host.set("read",lua.create_function(|_,_:String|Ok("return 2\n".to_owned())).unwrap()).unwrap();
        host.set("text_sha256",lua.create_function(|_,source:String|Ok(format!("{:x}",Sha256::digest(source.as_bytes())))).unwrap()).unwrap();
        lua.globals().set("host",host).unwrap();
        let hrns=lua.create_table().unwrap();
        hrns.set("delegate",true).unwrap();
        hrns.set("config",lua.to_value(&json!({"max_subagents":16,"elastic":{"models":[]},"docker":{"images":[]}})).unwrap()).unwrap();
        hrns.set("array",lua.create_function(|_,value:mlua::Value|Ok(value)).unwrap()).unwrap();
        hrns.set("object",lua.create_function(|lua,_:mlua::MultiValue|lua.create_table()).unwrap()).unwrap();
        hrns.set("tool",lua.create_function(|_,_:mlua::Value|Ok(())).unwrap()).unwrap();
        hrns.set("encode",lua.create_function(|lua,value:mlua::Value| {
            let json:serde_json::Value=lua.from_value(value)?;
            serde_json::to_string(&json).map_err(mlua::Error::external)
        }).unwrap()).unwrap();
        hrns.set("decode",lua.create_function(|lua,source:String| {
            let json:serde_json::Value=serde_json::from_str(&source).map_err(mlua::Error::external)?;
            lua.to_value(&json)
        }).unwrap()).unwrap();
        lua.globals().set("hrns",hrns.clone()).unwrap();
        lua.load(include_str!("../../lua/pipeline.lua")).exec().unwrap();
        let validate:mlua::Function=hrns.get("validate_pipeline").unwrap();
        let spec=||lua.to_value(&json!({"id":"one","output_prefix":"runs","steps":[
            {"id":"step","objective":"Do work","plugins":["plugin.lua"]}]})).unwrap();
        let receipt=|source:&str|lua.to_value(&json!({"plugin.lua":{"bytes":source.len(),
            "sha256":format!("{:x}",Sha256::digest(source.as_bytes()))}})).unwrap();
        validate.call::<()>((spec(),receipt("return 2\n"))).unwrap();
        let error=validate.call::<()>((spec(),receipt("return 1\n"))).unwrap_err();
        assert!(error.to_string().contains("queued pipeline dependency changed before snapshot: plugin.lua"));
        validate.call::<()>((spec(),mlua::Value::Nil)).unwrap();
    }

    #[test]
    fn queued_builder_rechecks_revision_source_bytes_before_generation() {
        let lua=Lua::new();
        let host=lua.create_table().unwrap();
        host.set("read_only",true).unwrap();
        host.set("allow_exec",false).unwrap();
        host.set("external_exec",false).unwrap();
        host.set("read",lua.create_function(|_,path:String|Ok(match path.as_str() {
            "revision.lua"=>"return 2\n","feedback.json"=>"{}",_=>panic!("unexpected read: {path}")}.to_owned())).unwrap()).unwrap();
        host.set("text_sha256",lua.create_function(|_,source:String|Ok(format!("{:x}",Sha256::digest(source.as_bytes())))).unwrap()).unwrap();
        lua.globals().set("host",host).unwrap();
        let hrns=lua.create_table().unwrap();
        hrns.set("delegate",true).unwrap();
        hrns.set("config",lua.to_value(&json!({"max_subagents":16,"max_requests":8,
            "model":"gpt-6-luna","elastic":{"models":[]},"docker":{"images":[]}})).unwrap()).unwrap();
        hrns.set("array",lua.create_function(|_,value:mlua::Value|Ok(value)).unwrap()).unwrap();
        hrns.set("object",lua.create_function(|lua,_:mlua::MultiValue|lua.create_table()).unwrap()).unwrap();
        hrns.set("tool",lua.create_function(|_,_:mlua::Value|Ok(())).unwrap()).unwrap();
        hrns.set("encode",lua.create_function(|lua,value:mlua::Value| {
            let json:serde_json::Value=lua.from_value(value)?;
            serde_json::to_string(&json).map_err(mlua::Error::external)
        }).unwrap()).unwrap();
        hrns.set("decode",lua.create_function(|lua,source:String| {
            let json:serde_json::Value=serde_json::from_str(&source).map_err(mlua::Error::external)?;
            lua.to_value(&json)
        }).unwrap()).unwrap();
        lua.globals().set("hrns",hrns.clone()).unwrap();
        lua.load(include_str!("../../lua/builder.lua")).exec().unwrap();
        let build:mlua::Function=hrns.get("build_harness").unwrap();
        let spec=||lua.to_value(&json!({"objective":"Generate a tool","rounds":1,"output_prefix":"training",
            "revision":{"source":"revision.lua","feedback":"feedback.json"},
            "cases":[{"objective":"Use the tool","outputs":[{"path":"out.txt","expected":"ok"}]}]})).unwrap();
        let context=||lua.to_value(&json!({"depth":0,"validate_only":true})).unwrap();
        let receipt=|source:&str|lua.to_value(&json!({"revision.lua":{"bytes":source.len(),
            "sha256":format!("{:x}",Sha256::digest(source.as_bytes()))},
            "feedback.json":{"bytes":2,"sha256":format!("{:x}",Sha256::digest(b"{}"))}})).unwrap();
        build.call::<()>((spec(),context(),mlua::Value::Nil,receipt("return 2\n"))).unwrap();
        let error=build.call::<()>((spec(),context(),mlua::Value::Nil,receipt("return 1\n"))).unwrap_err();
        assert!(error.to_string().contains("queued harness dependency changed before use: revision.lua"));
        build.call::<()>((spec(),context(),mlua::Value::Nil,mlua::Value::Nil)).unwrap();
    }
}

#[cfg(test)]
mod research_budget_tests {
    use mlua::{Lua,LuaSerdeExt};
    use serde_json::json;

    #[cfg(feature="standard")]
    #[test]
    fn module_test_advice_requires_observed_cargo_scope_and_keeps_unverified_status() {
        // Optional pinned old source is used only for the retained negative control.
        let source=std::env::var_os("HRNS_TEST_TOOLS_LUA").map(|p|std::fs::read_to_string(p).unwrap())
            .unwrap_or_else(||concat!(include_str!("../../lua/verify.lua"), "\n", include_str!("../../lua/tools.lua"), "\n", include_str!("../../lua/source_gate.lua")).to_owned());
        let cases=[
            (false,json!(["rustc","src/lib.rs"]),0,false),
            (true,json!(["rustc","src/lib.rs"]),0,false),
            (false,json!(["cargo","test","other"]),0,false),
            (true,json!(["cargo","test","other"]),0,true),
            (true,json!(["cargo","test","cache"]),0,false),
            (true,json!(["cargo","test","cache"]),101,false),
            (true,json!(["echo","cargo","test","other"]),0,false),
            (true,json!(["sh","-c","cargo test other | tail"]),0,false),
            (true,json!(["sh","-c","cargo test other"]),0,true),
        ];
        for (manifest,argv,exit,expected) in cases {
          for path in ["src/cache.rs","src/untrusted;touch injected.rs"] {
            let lua=Lua::new();
            lua.load(r#"
              host={preset='standard',coding_agent=true,task_mode=false,read_only=true,allow_exec=false}
              hrns={config={tool_output_bytes=4096},hooks={},tools={}}
              hrns.array=function(v)return v end
              hrns.object=function(v)return v end
              hrns.tool=function(v)hrns.tools[v.name]=v end
              hrns.prompt=hrns.prompt or function() end
              hrns.save=function()end
              hrns.prompt=function() end
              hrns.on=function(name,fn)
                hrns.hooks[name]=hrns.hooks[name] or {};table.insert(hrns.hooks[name],fn)
              end
              host.read=function(path)
                assert(path=='Cargo.toml')
                if has_manifest then return '[package]\nname="scope"' end
                error('manifest unavailable')
              end
            "#).exec().unwrap();
            super::load_test_policy(&lua, "standard");
            lua.globals().set("has_manifest",manifest).unwrap();
            let h:mlua::Table=lua.globals().get("hrns").unwrap();
            h.set("decode",lua.create_function(|lua,s:String| {
                let v:serde_json::Value=serde_json::from_str(&s).map_err(mlua::Error::external)?;lua.to_value(&v)
            }).unwrap()).unwrap();
            h.set("encode",lua.create_function(|lua,v:mlua::Value| {
                let v:serde_json::Value=lua.from_value(v)?;serde_json::to_string(&v).map_err(mlua::Error::external)
            }).unwrap()).unwrap();
            super::load_command_helpers(&lua);
            lua.load(&source).exec().unwrap();
            lua.globals().set("check_args",json!({"argv":argv}).to_string()).unwrap();
            lua.globals().set("write_args",json!({"path":path}).to_string()).unwrap();
            lua.globals().set("check_result",format!("exit_code={exit} timed_out=false\nstdout:\n\nstderr:\n")).unwrap();
            let result:serde_json::Value=lua.from_value(lua.load(r#"
              local state={id='scope',depth=0}
              for _,fn in ipairs(hrns.hooks.tool_end) do
                fn({name='write',arguments=write_args,result='{}',is_error=false},state)
              end
              for _,fn in ipairs(hrns.hooks.tool_end) do
                fn({name='exec',arguments=check_args,result=check_result,is_error=false},state)
              end
              local function finish()
                local advised=false
                for _,fn in ipairs(hrns.hooks.before_finish) do
                  local text=fn(state)
                  if type(text)=='string' and text:find('Run its tests now',1,true) then advised=true end
                end
                return advised
              end
              local first=finish();local second=finish()
              return {first=first,second=second,status=state.finish_status}
            "#).eval::<mlua::Value>().unwrap()).unwrap();
            assert_eq!(result,json!({"first":expected && path=="src/cache.rs","second":false,"status":"partial"}),"manifest={manifest}, argv={argv}, exit={exit}, path={path}");
          }
        }
    }

    #[test]
    #[cfg(feature = "standard")]
    fn verification_advice_distinguishes_source_from_reports_without_clearing_pending_checks() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,allow_exec=true,
            budget_status=function()return {requests_remaining=8,token_threshold_remaining=64000} end}
          hrns={config={},tools={},hooks={}}
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {};table.insert(hrns.hooks[name],fn)
          end
          hrns.array=function(v)return v end
          hrns.save=function()end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        let h:mlua::Table=lua.globals().get("hrns").unwrap();
        h.set("decode",lua.create_function(|lua,s:String| {
            let value:serde_json::Value=serde_json::from_str(&s).map_err(mlua::Error::external)?;
            lua.to_value(&value)
        }).unwrap()).unwrap();
        super::load_command_helpers(&lua);
        let tools=include_str!("../../lua/tools.lua");
        lua.load(tools.split("-- Optional source verification").next().unwrap()).exec().unwrap();
        lua.load(include_str!("../../lua/verify.lua")).exec().unwrap();
        lua.load(r#"
          local h=hrns
          local function emit(name,event,state)
            for _,fn in ipairs(h.hooks[name] or {})do fn(event,state)end
          end
          local function finish(state)
            for _,fn in ipairs(h.hooks.before_finish or {})do
              local result=fn(state);if type(result)=='string' then return result end
            end
          end
          local function edit(state,path)
            emit('tool_end',{name='write',arguments='{"path":"'..path..'"}',result='{}'},state)
          end
          local state={id='advice',depth=0}
          emit('run_start',{},state)
          edit(state,'src/main.rs')
          emit('tool_end',{name='exec',arguments='{"argv":["cargo","test"]}',result='exit_code=0 timed_out=false\nstdout:\n'},state)
          edit(state,'HANDOVER.md');edit(state,'live/report.csv')
          assert(finish(state)==nil,'documentation must not demand another source check')
          state.source_edit_needs_check=true
          edit(state,'HANDOVER.md')
          assert(finish(state)~=nil,'documentation must not erase an existing source check')
          emit('run_start',{},state);state.source_edit_needs_check=nil
          edit(state,'src/main.rs')
          emit('tool_end',{name='exec',arguments='{"argv":["cargo","test"]}',result='exit_code=0 timed_out=false\nstdout:\n'},state)
          edit(state,'src/main.rs')
          assert(finish(state)~=nil,'a later source edit must still request verification')
          assert(finish(state)==nil,'advice remains bounded to one deferral')
          assert(h.source_change_observed({name='exec',result='exit_code=0\nobserved_paths=[{"path":"out.csv","status":"created_bytes"}]\nstdout:'})==false)
          assert(h.source_change_observed({name='exec',result='exit_code=0\nobserved_paths=[{"path":"src/main.rs","status":"changed_bytes"}]\nstdout:'})==true)
          for _,status in ipairs({'changed_bytes','created_bytes','removed_bytes'}) do
            local event={name='exec',result='exit_code=0\nobserved_paths=[{"path":"white space.rs","status":"'..status..'"}]\nstdout:'}
            assert(h.exec_observed_change(event) and h.source_change_observed(event))
          end
          for _,result in ipairs({'exit_code=0\nstdout:',
            'exit_code=0\nobserved_paths=invalid\nstdout:',
            'exit_code=0\nobserved_paths=[]\nstdout:',
            'exit_code=0\nobserved_paths=[{"path":"a.rs","status":"same_bytes"}]\nstdout:'}) do
            assert(not h.exec_observed_change({name='exec',result=result}))
            assert(not h.source_change_observed({name='exec',result=result}))
          end
          local unnamed={name='exec',result='exit_code=1\nobserved_paths=[{"status":"changed_bytes"}]\nstdout:'}
          assert(h.exec_observed_change(unnamed) and not h.source_change_observed(unnamed))
        "#).exec().unwrap();
    }

    #[test]
    fn full_compaction_keeps_the_end_of_a_named_source_read() {
        let lua=Lua::new();
        let host=lua.create_table().unwrap();
        host.set("preset","full").unwrap();host.set("coding_agent",true).unwrap();
        host.set("task_mode",false).unwrap();
        lua.globals().set("host",host).unwrap();
        let hrns=lua.create_table().unwrap();
        hrns.set("config",lua.to_value(&json!({"context_bytes":8192})).unwrap()).unwrap();
        hrns.set("encode",lua.create_function(|lua,value:mlua::Value| {
            let json:serde_json::Value=lua.from_value(value)?;
            serde_json::to_string(&json).map_err(mlua::Error::external)
        }).unwrap()).unwrap();
        hrns.set("decode",lua.create_function(|lua,source:String| {
            let json:serde_json::Value=serde_json::from_str(&source).map_err(mlua::Error::external)?;
            lua.to_value(&json)
        }).unwrap()).unwrap();
        lua.globals().set("hrns",hrns).unwrap();
        lua.load(r#"
          hrns.array=function(value) return value end
          hrns.utf8_prefix=function(value,limit) return value:sub(1,limit) end
          hrns.truncate=function(value,limit) return value:sub(1,limit) end
          hrns.save=function() end
          hrns.emit=function() end
          hrns.model=function(_,request)
            assert(request.messages[2].content:find('140: function target_symbol',1,true))
            return {message={content='Source was read'},requests=1,tokens=10}
          end
        "#).exec().unwrap();
        crate::runtime::tests::load_input_helpers(&lua);
        super::load_test_policy(&lua, "full");
        lua.load(include_str!("../../lua/compaction.lua")).exec().unwrap();
        let kept:bool=lua.load(r#"
          local lines={}
          for i=1,139 do lines[#lines+1]=i..': filler line with enough bytes to clip\n' end
          lines[#lines+1]='140: function target_symbol()\n'
          local source=hrns.encode({path='lua/standard.lua',content=table.concat(lines),next_line=141})
          local seen={['lua/standard.lua']={sha256=string.rep('a',64),prefix=140,covered={{1,140}}}}
          local state={system='system',read_many_seen=seen,messages={
            {role='system',content='system'},
            {role='user',content='Improve target_symbol in lua/standard.lua',_hrns_original_input='Improve target_symbol in lua/standard.lua',_hrns_user_text_span={0,41}},
            {role='assistant',tool_calls={{id='read-1',['function']={name='read_many',arguments='{}'}}}},
            {role='tool',tool_call_id='read-1',content=hrns.encode({hrns.decode(source)})},
          }}
          hrns.compact(state,8192)
          return state.messages[2].content:find('140: function target_symbol',1,true)~=nil
            and state.read_many_seen==seen
        "#).eval().unwrap();
        assert!(kept);
    }

    #[test]
    fn full_compaction_keeps_relevant_read_until_a_later_edit() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false}
          hrns={config={context_bytes=8192}}
          hrns.array=function(v) return v end
          hrns.utf8_prefix=function(v,n) return v:sub(1,n) end
          hrns.truncate=function(v,n) return v:sub(1,n) end
          hrns.save=function() end
          hrns.emit=function() end
          hrns.model=function() return {message={content='Earlier reads summarized'},requests=1,tokens=10} end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        let hrns:mlua::Table=lua.globals().get("hrns").unwrap();
        hrns.set("encode",lua.create_function(|lua,value:mlua::Value| {
            let json:serde_json::Value=lua.from_value(value)?;
            serde_json::to_string(&json).map_err(mlua::Error::external)
        }).unwrap()).unwrap();
        hrns.set("decode",lua.create_function(|lua,source:String| {
            let json:serde_json::Value=serde_json::from_str(&source).map_err(mlua::Error::external)?;
            lua.to_value(&json)
        }).unwrap()).unwrap();
        crate::runtime::tests::load_input_helpers(&lua);
        lua.load(include_str!("../../lua/compaction.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local target='eval/test_native_terminal.py'
          local relevant=string.rep('570: edit_many RELEVANT_SOURCE_LINE\n',65)
          local unrelated=string.rep('1: import UNRELATED_HEADER\n',65)
          local function call(id,name,args)
            return {role='assistant',tool_calls={{id=id,['function']={name=name,arguments=hrns.encode(args)}}}}
          end
          local relevant_sha=string.rep('a',64)
          local unrelated_sha=string.rep('b',64)
          local function read(id,content,sha)
            return call(id,'read_many',{ranges={{path=target}}}),
              {role='tool',tool_call_id=id,content=hrns.encode({{path=target,
                content=content,sha256=sha,start_line=570}})}
          end
          local first,first_result=read('first',relevant,relevant_sha)
          local second,second_result=read('second',unrelated,unrelated_sha)
          local state={system='system',messages={{role='system',content='system'},
            {role='user',content='Improve edit_many in eval/test_native_terminal.py',_hrns_original_input='Improve edit_many in eval/test_native_terminal.py',_hrns_user_text_span={0,49}},
            first,first_result,second,second_result}}
          hrns.compact(state,8192)
          local kept=state.messages[2].content:find('RELEVANT_SOURCE_LINE',1,true)~=nil
          local observed_hash=state.messages[2].content:find(relevant_sha,1,true)~=nil
            and state.messages[2].content:find(unrelated_sha,1,true)==nil
          local whole_file_claim=state.messages[2].content:find('"complete":true',1,true)~=nil
          local edit=call('edit','edit',{path=target,old='before',new='after'})
          local after,after_result=read('after',unrelated,unrelated_sha)
          local changed={system='system',messages={{role='system',content='system'},
            {role='user',content='Improve edit_many in eval/test_native_terminal.py',_hrns_original_input='Improve edit_many in eval/test_native_terminal.py',_hrns_user_text_span={0,49}},
            first,first_result,edit,{role='tool',tool_call_id='edit',content='changed'},
            after,after_result}}
          hrns.compact(changed,8192)
          local stale=changed.messages[2].content:find('RELEVANT_SOURCE_LINE',1,true)~=nil
          return {kept=kept,stale=stale,observed_hash=observed_hash,
            whole_file_claim=whole_file_claim}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"kept":true,"stale":false,
            "observed_hash":true,"whole_file_claim":false}));
    }

    #[test]
    fn verification_guidance_is_emitted_once_per_command_result() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,budget_status=function() return {requests_remaining=5} end}
          hrns={config={max_total_tokens=100000,context_bytes=131072},tools={},hooks={}}
          hrns.array=function(value) return value end
          hrns.object=function() return {} end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.emit=function() end
          hrns.direct_change=function() return false end
          hrns.exec_observed_change=function() return false end
          hrns.decode=function(value)
            if value:find('build',1,true) then return {argv={'cargo','build'}} end
            return {argv={'cargo','check'}}
          end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local state={id='guidance',depth=0}
          local function event(name,value)
            for _,fn in ipairs(hrns.hooks[name] or {}) do fn(value,state) end
          end
          local function advice()
            local request={messages=hrns.array({{role='user',content='continue'}}),
              tools={{['function']={name='exec'}}}}
            event('before_request',request)
            return #request.messages
          end
          event('tool_end',{name='exec',result='exit_code=1 timed_out=false',arguments='{}'})
          local failed_first=advice()
          local failed_again=advice()
          event('tool_end',{name='exec',result='exit_code=2 timed_out=false',arguments='{}'})
          local failed_next=advice()
          event('tool_end',{name='exec',result='exit_code=0 timed_out=false',
            arguments='{"argv":["cargo","check"]}'})
          local static_first=advice()
          local static_again=advice()
          event('tool_end',{name='exec',result='exit_code=0 timed_out=false',
            arguments='{"argv":["cargo","build"]}'})
          local static_next=advice()
          return {failed_first=failed_first,failed_again=failed_again,
            failed_next=failed_next,static_first=static_first,
            static_again=static_again,static_next=static_next}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"failed_first":2,"failed_again":1,"failed_next":2,
            "static_first":2,"static_again":1,"static_next":2}));
    }

    #[test]
    fn full_workflow_points_to_repeatedly_read_source_once() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,budget_status=function() return
            {requests_remaining=5,token_threshold_remaining=50000,
             last_measured_input_tokens=10000} end}
          hrns={config={max_total_tokens=180000},tools={},hooks={}}
          hrns.array=function(value) return value end
          hrns.object=function() return {} end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.decode=function(value)
            if value=='skipped' then return {{path='lua/tools.lua',content=''}} end
            return {{path='lua/tools.lua',content='1: local h = hrns'}}
          end
          hrns.encode=function(value)
            if type(value)=='string' then return '"'..value..'"' end
            return '{}'
          end
          hrns.direct_change=function() return false end
          hrns.exec_observed_change=function() return false end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local state={id='focus',depth=0}
          local function event(name,value)
            for _,fn in ipairs(hrns.hooks[name] or {}) do fn(value,state) end
          end
          local function request()
            local value={messages=hrns.array({{role='user',content='edit'}})}
            hrns.work_progress_feedback(value,state)
            return value
          end
          event('run_start',{})
          event('tool_end',{name='read_many',arguments='{}',result='skipped',is_error=false})
          event('tool_end',{name='read_many',arguments='{}',result='[]',is_error=false})
          local before=#request().messages
          event('tool_end',{name='read_many',arguments='{}',result='[]',is_error=false})
          event('tool_end',{name='search',arguments='{}',result='[]',is_error=false})
          local advised=request()
          local repeated=#request().messages
          event('assistant',{})
          local after=#request().messages
          return {before=before,focus=advised.messages[2].content:find('"lua/tools.lua"',1,true)~=nil,
            next_action=advised.messages[2].content:find('Choose the next action now',1,true)~=nil,
            no_rediscovery=advised.messages[2].content:find('Do not restart broad repository or handoff discovery',1,true)~=nil,
            repeated=repeated,after=after}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"before":1,"focus":true,"next_action":true,
            "no_rediscovery":true,"repeated":2,"after":1}));
    }

    #[test]
    fn full_workflow_notices_repeated_read_many_result_only_when_visible() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,budget_status=function() return {requests_remaining=5} end}
          hrns={config={max_total_tokens=180000},tools={},hooks={}}
          hrns.array=function(value) return value end
          hrns.object=function() return {} end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.decode=function() return {} end
          hrns.encode=function() return '{}' end
          hrns.emit=function() end
          hrns.direct_change=function() return false end
          hrns.exec_observed_change=function() return false end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local state={id='repeat',depth=0}
          local function event(value)
            for _,fn in ipairs(hrns.hooks.tool_end or {}) do fn(value,state) end
          end
          event({name='read_many',arguments='{}',result='[{"already_read_through":10}]',call_id='one'})
          event({name='read_many',arguments='{}',result='[{"already_read_through":10}]',call_id='two'})
          local hidden={messages=hrns.array({{role='user',content='continue'}})}
          hrns.inspection_feedback(hidden,state)
          event({name='read_many',arguments='{}',result='[{"already_read_through":10}]',call_id='three'})
          local visible={messages=hrns.array({{role='tool',tool_call_id='three',content='[{"already_read_through":10}]'}})}
          hrns.inspection_feedback(visible,state)
          local later={messages=hrns.array({{role='user',content='continue'}})}
          hrns.inspection_feedback(later,state)
          return {hidden=#hidden.messages,visible=#visible.messages,later=#later.messages,
            named=visible.messages[2].content:find('read_many',1,true)~=nil}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"hidden":1,"visible":2,"later":1,"named":true}));
    }

    #[test]
    #[cfg(feature = "full")]
    fn full_edit_many_rechecks_each_guard_at_write_time() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,read_only=false,allow_exec=false}
          hrns={config={tool_output_bytes=1024},hooks={},tools={}}
          hrns.array=function(v) return v end
          hrns.object=function(v) return v end
          hrns.on=function() end
          hrns.truncate=function(v) return v end
          hrns.tool=function(def) hrns.tools[def.name]=def end
          hrns.prompt=hrns.prompt or function() end
          local bytes={['a.txt']='first', ['b.txt']='second'}
          local hashes={first=string.rep('a',64),second=string.rep('b',64),
            changed=string.rep('c',64)}
          host.text_sha256=function(v) return hashes[v] or string.rep('d',64) end
          host.read=function(path)
            if path=='b.txt' then bytes['a.txt']='changed' end
            return bytes[path]
          end
          host.write=function(path,content,expected)
            assert(not expected or host.text_sha256(bytes[path])==expected,
              'write-time guard mismatch')
            bytes[path]=content
          end
          file_bytes=bytes
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/coding_tools.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local result=hrns.tools.edit_many.run({changes={
            {path='a.txt',old='first',new='first updated',expected_sha256=string.rep('a',64)},
            {path='b.txt',old='second',new='second updated',expected_sha256=string.rep('b',64)},
          }})
          return {status=result.status,changed=#result.changed_paths,
            uncertain=result.uncertain_path,first=file_bytes['a.txt'],second=file_bytes['b.txt']}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"status":"partial","changed":0,"uncertain":"a.txt",
            "first":"changed","second":"second"}));
    }

    #[test]
    #[cfg(feature = "full")]
    fn full_same_file_edit_many_reads_and_writes_once_and_keeps_shared_guard() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,read_only=false,allow_exec=false}
          hrns={config={tool_output_bytes=1024},hooks={},tools={}}
          hrns.array=function(v) return v end;hrns.object=function(v) return v end
          hrns.on=function() end;hrns.truncate=function(v) return v end
          hrns.tool=function(def) hrns.tools[def.name]=def end
          hrns.prompt=hrns.prompt or function() end
          reads,writes=0,0;bytes='first';mutate=false
          host.text_sha256=function(value)return value=='first' and string.rep('a',64) or string.rep('b',64) end
          host.read=function(path)
            reads=reads+1
            if path=='other.txt' then if mutate then bytes='changed' end;return 'other' end
            return bytes
          end
          host.write=function(path,content,expected)
            writes=writes+1
            assert(not expected or host.text_sha256(bytes)==expected,'write-time guard mismatch')
            bytes=content
          end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/coding_tools.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local changes={{path='one.txt',old='fir',new='FIR',expected_sha256=string.rep('a',64)},
                         {path='one.txt',old='st',new='ST'}}
          local ok=hrns.tools.edit_many.run({changes=changes})
          assert(reads==1 and writes==1 and bytes=='FIRST' and #ok.changed_paths==1)
          bytes='first';mutate=true;reads=0;writes=0
          changes[#changes+1]={path='other.txt',old='other',new='OTHER'}
          local partial=hrns.tools.edit_many.run({changes=changes})
          return {status=partial.status,changed=#partial.changed_paths,reads=reads,writes=writes,
                  uncertain=partial.uncertain_path,bytes=bytes}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"status":"partial","changed":0,"reads":2,"writes":1,
            "uncertain":"one.txt","bytes":"changed"}));
    }

    #[test]
    #[cfg(feature = "full")]
    fn coding_test_expectation_advice_is_once_and_does_not_change_command_results() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='standard',coding_agent=true,task_mode=false,read_only=true,allow_exec=true}
          hrns={config={tool_output_bytes=2048,command_timeout_secs=60},hooks={},tools={}}
          hrns.array=function(v) return v end
          hrns.object=function(v) return v end
          hrns.on=function() end
          hrns.encode=function() return '{}' end
          hrns.tool=function(def) hrns.tools[def.name]=def end
          hrns.prompt=hrns.prompt or function() end
          calls=0
          result={exit_code=1,timed_out=false,truncated=false,stdout='compiler failed',stderr=''}
          host.exec=function() calls=calls+1;return result end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "standard");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        lua.load(r#"
          local ctx={state={id='test'}}
          local function run() return hrns.tools.exec.run({command='cargo test'},ctx) end
          assert(not run():find('test_review=',1,true))
          result.stdout='test original_assertion ... FAILED\n'
          result.truncated=true
          assert(not run():find('test_review=',1,true))
          result.truncated=false;result.timed_out=true
          assert(not run():find('test_review=',1,true))
          result.timed_out=false;result.outcome_unknown=true
          assert(not run():find('test_review=',1,true))
          result.outcome_unknown=nil
          local noted=run()
          assert(noted:find('exit_code=1 timed_out=false truncated=false',1,true))
          assert(noted:find('test_review=',1,true))
          assert(noted:find('test original_assertion ... FAILED',1,true))
          assert(not run():find('test_review=',1,true))
          assert(calls==6 and ctx.state.test_expectation_noted)
          assert(ctx.state.finish_status==nil and ctx.state.source_edit_needs_check==nil)
          ctx.state={id='task'};host.task_mode=true
          assert(not run():find('test_review=',1,true))
          local h=hrns
          local source_check_before=h.source_check_before
          host.task_mode=false;h.source_check_before=nil
          assert(not run():find('test_review=',1,true))
          h.source_check_before=source_check_before;result.exit_code=0
          assert(not run():find('test_review=',1,true))
          assert(calls==9)
        "#).exec().unwrap();
    }

    #[test]
    #[cfg(feature = "full")]
    fn full_post_edit_lua_syntax_requires_written_byte_identity() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,read_only=true,allow_exec=false,
            text_sha256=function() return 'written' end,
            lua_syntax=function() return {path='script.lua',syntax='valid',sha256=checked,bytes=8} end}
          hrns={config={tool_output_bytes=512},hooks={}}
          hrns.array=function(v) return v end
          hrns.object=function(v) return v end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.on=function() end
          hrns.truncate=function(v) return v end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          checked='other'
          local stale=hrns.post_edit_lua_syntax('script.lua','return 1')
          checked='written'
          local matching=hrns.post_edit_lua_syntax('script.lua','return 1')
          local large=hrns.post_edit_lua_syntax('script.lua',string.rep('x',524289))
          return {stale.syntax,matching.syntax,matching.sha256,large.syntax}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!(["unbound","valid","written","unbound"]));
    }

    #[test]
    fn full_unchecked_source_edit_cannot_finish_as_completed() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,read_only=true,allow_exec=false}
          hrns={config={tool_output_bytes=512},hooks={}}
          hrns.array=function(value) return value end
          hrns.object=function(value) return value end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.decode=function(value)
            if value=='check' then return {argv={'cargo','test'}} end
            if value=='help_check' then return {argv={'cargo','test','--help'}} end
            if value=='list_check' then return {argv={'cargo','test','--','--list'}} end
            if value=='collect_check' then return {argv={'pytest','--collect-only'}} end
            if value=='unrelated_check' then return {argv={'node','--check','other.js'}} end
            if value=='noop' then return {argv={'/usr/bin/true'}} end
            if value=='lua_edit' then return {path='script.lua'} end
            if value=='valid_lua' then return {path='script.lua',syntax='valid',sha256=string.rep('a',64)} end
            if value=='other_lua' then return {path='other.lua',syntax='valid',sha256=string.rep('b',64)} end
            return {path='src/main.rs'}
          end
          hrns.save=function() end
          hrns.direct_change=function(event) return event.name=='edit' end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local state={id='edit',depth=0,finish_explicit=true}
          local function event(name,value)
            for _,fn in ipairs(hrns.hooks[name] or {}) do fn(value,state) end
          end
          event('tool_end',{name='edit',arguments='{}',result='changed',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(state) end
          local unchecked=state.finish_status
          state.finish_status=nil
          event('tool_end',{name='exec',arguments='{}',result='exit_code=1 timed_out=false',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(state) end
          local failed=state.finish_status
          state.finish_status=nil
          event('tool_end',{name='exec',arguments='noop',result='exit_code=0 timed_out=false',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(state) end
          local noop=state.finish_status
          state.finish_status=nil
          event('tool_end',{name='exec',arguments='unrelated_check',result='exit_code=0 timed_out=false',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(state) end
          local unrelated=state.finish_status
          state.finish_status=nil
          local information={}
          for _,arguments in ipairs({'help_check','list_check','collect_check'}) do
            event('tool_end',{name='exec',arguments=arguments,result='exit_code=0 timed_out=false',is_error=false})
            for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(state) end
            information[#information+1]=state.finish_status
            state.finish_status=nil
          end
          event('tool_end',{name='exec',arguments='check',result='exit_code=0 timed_out=false',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(state) end
          local lua_state={id='lua-edit',depth=0,finish_explicit=true}
          local function lua_event(value)
            for _,fn in ipairs(hrns.hooks.tool_end or {}) do fn(value,lua_state) end
          end
          lua_event({name='edit',arguments='lua_edit',result='changed',is_error=false})
          lua_event({name='lua_syntax',arguments='{}',result='other_lua',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(lua_state) end
          local other=lua_state.finish_status
          lua_state.finish_status=nil
          lua_event({name='lua_syntax',arguments='{}',result='valid_lua',is_error=false})
          for _,fn in ipairs(hrns.hooks.before_finish or {}) do fn(lua_state) end
          return {unchecked=unchecked,failed=failed,noop=noop,unrelated=unrelated,
            information=information,
            checked=state.finish_status or 'completed',
            other_lua=other,checked_lua=lua_state.finish_status or 'completed'}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"unchecked":"partial","failed":"partial","noop":"partial",
            "unrelated":"partial","information":["partial","partial","partial"],
            "checked":"completed",
            "other_lua":"partial","checked_lua":"completed"}));
    }

    #[test]
    #[cfg(feature = "full")]
    fn full_first_unchecked_edit_gets_one_check_opportunity_before_finish() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,allow_exec=true,
            budget_status=function() return {requests_remaining=3,
              token_threshold_remaining=20000} end}
          hrns={hooks={}}
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/verify.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local state={id='first-edit',depth=0,source_edit_needs_check=true,source_edit_extensions={rs=true},plan={}}
          local function finish()
            for _,fn in ipairs(hrns.hooks.before_finish) do
              local advice=fn(state)
              if advice then return advice end
            end
          end
          local first=finish()
          local repeated=finish()
          state.source_edit_needs_check=nil
          local checked=finish()
          return {first=first,repeated=repeated,checked=checked}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert!(result["first"].as_str().unwrap().contains("cargo check"));
        assert!(result["repeated"].is_null());
        assert!(result["checked"].is_null());
    }

    #[test]
    fn full_multi_lua_checks_require_every_verified_changed_path() {
        let lua = Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,read_only=true,allow_exec=false}
          hrns={config={tool_output_bytes=512},hooks={}}
          hrns.array=function(v) return v end
          hrns.object=function(v) return v end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.on=function(n,f)
            hrns.hooks[n]=hrns.hooks[n] or {}
            table.insert(hrns.hooks[n],f)
          end
          hrns.decode=function(v) return receipts[v] end
          hrns.save=function() end
          receipts={
            multi={changed_paths={'a.lua','b.lua'}},
            mixed={changed_paths={'a.lua','b.rs'}},
            uncertain={changed_paths={'a.lua','b.lua'},uncertain_path='c.lua',effects_may_have_occurred=true},
            single_a={path='a.lua'},
            single_b={path='b.lua'},
            single_rust={path='main.rs'},
            a={path='a.lua',syntax='valid',sha256=string.rep('a',64)},
            b={path='b.lua',syntax='valid',sha256=string.rep('b',64)},
            invalid={path='b.lua',syntax='invalid'}
          }
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        let result: mlua::Value = lua.load(r#"
          local function run(edit,checks)
            local state={id='node-check',depth=0,finish_explicit=true}
            local function emit(e)
              for _,f in ipairs(hrns.hooks.tool_end) do f(e,state) end
            end
            emit({name='edit_many',result=edit,is_error=false})
            for _,check in ipairs(checks) do
              emit({name='lua_syntax',result=check,is_error=check=='invalid'})
            end
            for _,f in ipairs(hrns.hooks.before_finish) do f(state) end
            return state.finish_status or 'completed'
          end
          local function sequential(mixed)
            local state={id='node-check',depth=0,finish_explicit=true}
            local function emit(e)
              for _,f in ipairs(hrns.hooks.tool_end) do f(e,state) end
            end
            emit({name='write',arguments='single_a',result='written',is_error=false})
            emit({name='write',arguments=mixed and 'single_rust' or 'single_b',result='written',is_error=false})
            emit({name='lua_syntax',result='b',is_error=false})
            for _,f in ipairs(hrns.hooks.before_finish) do f(state) end
            local mid=state.finish_status or 'completed'
            state.finish_status=nil
            emit({name='lua_syntax',result='a',is_error=false})
            for _,f in ipairs(hrns.hooks.before_finish) do f(state) end
            return {mid,state.finish_status or 'completed'}
          end
          return {run('multi',{'a','b'}),run('multi',{'a'}),run('multi',{'a','a'}),
            run('multi',{'a','invalid'}),run('multi',{'b','a'}),
            run('mixed',{'a','b'}),run('uncertain',{'a','b'}),
            sequential(false),sequential(true)}
        "#).eval().unwrap();
        let result: serde_json::Value = lua.from_value(result).unwrap();
        assert_eq!(result, json!(["completed", "partial", "partial", "partial",
            "completed", "partial", "partial", ["partial", "completed"], ["partial", "partial"]]));
    }

    #[test]
    fn full_node_check_requires_each_exact_changed_javascript_path() {
        let lua = Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false,read_only=true,allow_exec=false}
          hrns={config={tool_output_bytes=512},hooks={}}
          hrns.array=function(v) return v end
          hrns.object=function(v) return v end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.on=function(n,f)
            hrns.hooks[n]=hrns.hooks[n] or {}
            table.insert(hrns.hooks[n],f)
          end
          hrns.decode=function(v) return receipts[v] end
          hrns.save=function() end
          receipts={
            single={path='first.js'},
            multi={changed_paths={'first.js','second.js'}},
            first={argv={'node','--check','first.js'}},
            second={argv={'node','--check','second.js'}},
            other={argv={'node','--check','other.js'}},
            rust={argv={'cargo','test'}}
          }
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/tools.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/source_gate.lua")).exec().unwrap();
        let result: mlua::Value = lua.load(r#"
          local function run(edit,checks)
            local state={id='node-check',depth=0,finish_explicit=true}
            local function emit(e)
              for _,f in ipairs(hrns.hooks.tool_end) do f(e,state) end
            end
            if edit=='single' then
              emit({name='edit',arguments=edit,result='changed',is_error=false})
            else
              emit({name='edit_many',result=edit,is_error=false})
            end
            for _,check in ipairs(checks) do
              emit({name='exec',arguments=check,
                result='exit_code=0 timed_out=false',is_error=false})
            end
            for _,f in ipairs(hrns.hooks.before_finish) do f(state) end
            return state.finish_status or 'completed'
          end
          return {run('single',{'first'}),run('single',{'other'}),
            run('multi',{'first'}),run('multi',{'first','second'}),
            run('multi',{'first','first'}),run('single',{'rust'})}
        "#).eval().unwrap();
        let result: serde_json::Value = lua.from_value(result).unwrap();
        assert_eq!(result,json!(["completed","partial","partial","completed",
            "partial","partial"]));
    }

    #[test]
    fn full_workflow_prompts_for_a_check_once_after_an_edit() {
        let lua=Lua::new();
        lua.load(r#"
          remaining=50000
          host={preset='full',coding_agent=true,budget_status=function() return
            {requests_remaining=4,token_threshold_remaining=remaining,
             last_measured_input_tokens=10000} end}
          hrns={config={max_total_tokens=180000},tools={},hooks={}}
          hrns.array=function(value) return value end
          hrns.object=function() return {} end
          hrns.encode=function(value) return '"'..value..'"' end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.direct_change=function(event) return event.name=='edit' end
          hrns.exec_observed_change=function() return false end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local h=hrns
          local state={id='work',depth=0}
          local function event(name,value)
            for _,fn in ipairs(h.hooks[name] or {}) do fn(value,state) end
          end
          local function request()
            local value={messages=h.array({{role='user',content='edit code'}})}
            h.work_progress_feedback(value,state)
            return value
          end
          event('run_start',{})
          local before=#request().messages
          event('tool_end',{name='edit',arguments='{}',result='changed',is_error=false})
          state.source_edit_needs_check=true
          state.source_edit_lua_paths={['lua/tools.lua']=true}
          local advised=request()
          local once=#advised.messages==2
            and advised.messages[2].content:find('relevant build or check',1,true)~=nil
            and advised.messages[2].content:find('lua_syntax on each pending Lua path now: "lua/tools.lua"',1,true)~=nil
          event('assistant',{})
          local repeated=#request().messages
          -- This is above the final-report reserve, but two ordinary input
          -- contexts can consume it before a separate verification request.
          remaining=22453
          local urgent=request()
          local warned=#urgent.messages==2
            and urgent.messages[2].content:find('last request with execution tools',1,true)~=nil
            and urgent.messages[2].content:find('check_argv on write',1,true)~=nil
          local rebuilt=#request().messages==2
          event('assistant',{})
          local again=#request().messages
          return {before=before,once=once,repeated=repeated,warned=warned,rebuilt=rebuilt,again=again}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"before":1,"once":true,"repeated":1,"warned":true,"rebuilt":true,"again":1}));
    }

    #[test]
    fn full_workflow_warns_once_before_edit_when_five_contexts_exceed_budget() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,budget_status=function() return
            {requests_remaining=8,token_threshold_remaining=55000,
             last_measured_input_tokens=10000} end}
          hrns={config={max_total_tokens=120000},tools={},hooks={}}
          hrns.array=function(value) return value end
          hrns.object=function() return {} end
          hrns.encode=function(value) return type(value)=='table' and '{}' or '"'..value..'"' end
          hrns.decode=function() return {} end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.direct_change=function() return false end
          hrns.exec_observed_change=function() return false end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        lua.load("hrns.observations={}; hrns.emit=function(_,event) table.insert(hrns.observations,event) end").exec().unwrap();
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:bool=lua.load(r#"
          local state={id='work',depth=0}
          for _,fn in ipairs(hrns.hooks.run_start or {}) do fn({},state) end
          for _,name in ipairs({'inspect_project','search_many','read_many'}) do
            for _,fn in ipairs(hrns.hooks.tool_end or {}) do
              fn({name=name,arguments='{}',result='{}',is_error=false},state)
            end
          end
          local request={messages=hrns.array({{role='user',content='edit code'}})}
          hrns.work_progress_feedback(request,state)
          local warned=#request.messages==2
            and request.messages[2].content:find('check_argv on the edit',1,true)~=nil
          for _,fn in ipairs(hrns.hooks.assistant or {}) do fn({},state) end
          local repeated={messages=hrns.array({{role='user',content='edit code'}})}
          hrns.work_progress_feedback(repeated,state)
          for _,fn in ipairs(hrns.hooks.before_save or {}) do fn(state) end
          local saved=state.work_progress_v1
          local cold={id='cold',depth=0,work_progress_v1={version=1,calls=3,pre_edit=true}}
          for _,fn in ipairs(hrns.hooks.before_save or {}) do fn(cold) end
          local cold_preserved=cold.work_progress_v1.calls==3
          for _,fn in ipairs(hrns.hooks.run_start or {}) do fn({resumed=true},cold) end
          for _,fn in ipairs(hrns.hooks.before_save or {}) do fn(cold) end
          cold_preserved=cold_preserved and cold.work_progress_v1.calls==3
          for _,fn in ipairs(hrns.hooks.run_start or {}) do fn({resumed=true},state) end
          local resumed={messages={{role='user',content='continue'}}}
          hrns.work_progress_feedback(resumed,state)
          local preserved=#resumed.messages==1 and saved.calls==3 and saved.pre_edit==true
          for _,fn in ipairs(hrns.hooks.run_start or {}) do fn({resumed=false},state) end
          for _,fn in ipairs(hrns.hooks.before_save or {}) do fn(state) end
          local reset=state.work_progress_v1.calls==nil and state.work_progress_v1.pre_edit==nil
          return cold_preserved and preserved and reset and warned and #repeated.messages==1 and #hrns.observations==1
            and hrns.observations[1].type=='work_progress_feedback'
            and hrns.observations[1].reason=='pre_edit_budget'
            and hrns.observations[1].inspection_calls==3
        "#).eval().unwrap();
        assert!(result);
    }

    #[test]
    fn full_tui_discovers_parent_tools_without_hiding_coding_or_headless_tools() {
        for tui in [false, true] {
            let lua = Lua::new();
            lua.load(r#"
                host={config={},array=function(value) return value end,
                      json_encode=function(value) return value.name end}
            "#).exec().unwrap();
            if tui {
                lua.load("host.queue_job=function() end").exec().unwrap();
            }
            lua.load(include_str!("../../lua/core.lua")).exec().unwrap();
            super::load_test_policy(&lua, "full");
            lua.load(include_str!("../../lua/model.lua")).exec().unwrap();
            lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
            lua.load(include_str!("../../lua/tool_routing.lua")).exec().unwrap();
            lua.load(r#"
                local h=hrns
                local function register(name,mode)
                  h.tool{name=name,description=name,parameters=h.object({}),disclosure=mode,run=function() end}
                end
                register("exec","eager")
                h.finalize_discovery()
                assert(not h.tools.tool_discover)
                register("build_harness","deferred")
                register("run_pipeline","deferred")
                h.finalize_discovery()
                local state={depth=0}
                local function names()
                  local found={}
                  for _,schema in ipairs(h.schemas(nil,state)) do found[schema['function'].name]=true end
                  return found
                end
                local initial=names()
                assert(initial.exec and initial.tool_discover and initial.tool_call)
                assert(not initial.run_pipeline and not initial.build_harness)
                local result=h.tools.tool_discover.run({query='pipeline'},{state=state})
                assert(#result.enabled==1 and result.enabled[1]=='run_pipeline')
                local after=names()
                assert(after.exec and after.tool_discover and after.run_pipeline and not after.build_harness)
                state={depth=0}
                assert(not names().run_pipeline)
            "#).exec().unwrap();
        }
    }

    #[test]
    #[cfg(feature = "standard")]
    fn unavailable_selected_dependency_gets_one_bounded_reconsideration_not_escalation() {
        let cases = [
            ("exec", false, false, true, 0, 10, 64000, None, true),
            ("edit", false, false, true, 0, 10, 64000, None, true),
            ("edit_many", false, false, true, 0, 10, 64000, None, true),
            ("exec", true, false, true, 0, 10, 64000, None, false),
            ("exec", false, true, true, 0, 10, 64000, None, false),
            ("exec", false, false, false, 0, 10, 64000, None, false),
            ("exec", false, false, true, 1, 10, 64000, None, false),
            ("exec", false, false, true, 0, 1, 64000, None, false),
            ("exec", false, false, true, 0, 10, 8191, None, false),
            ("exec", false, false, true, 0, 10, 64000, Some(30000), false),
        ];
        for (tool,task,readonly,allow,depth,requests,tokens,wall,expected) in cases {
            let scenarios=if tool=="exec" && !task && !readonly && allow && depth==0 && requests==10 && tokens==64000 && wall.is_none() {
                vec!["missing","sandbox","success","other","timeout","clipped","cleared"]
            } else {vec!["missing"]};
            for scenario in scenarios {
            let lua=Lua::new();
            lua.load(r#"
              host={coding_agent=true,preset='full'}
              hrns={config={},tools={},hooks={}}
              hrns.array=function(v)return v end
              hrns.object=function()return {} end
              hrns.tool=function(v)hrns.tools[v.name]=v end
              hrns.prompt=hrns.prompt or function() end
              hrns.emit=function()end
              hrns.prompt=function() end
              hrns.on=function(name,fn)
                hrns.hooks[name]=hrns.hooks[name] or {};table.insert(hrns.hooks[name],fn)
              end
            "#).exec().unwrap();
            super::load_test_policy(&lua, "full");
            let host:mlua::Table=lua.globals().get("host").unwrap();
            host.set("task_mode",task).unwrap();host.set("read_only",readonly).unwrap();host.set("allow_exec",allow).unwrap();
            host.set("budget_status",lua.create_function(move |lua,()|lua.to_value(&json!({
                "requests_remaining":requests,"token_threshold_remaining":tokens,"wall_time_remaining_ms":wall
            }))).unwrap()).unwrap();
            let h:mlua::Table=lua.globals().get("hrns").unwrap();
            h.set("decode",lua.create_function(|lua,s:String| {
                let value:serde_json::Value=serde_json::from_str(&s).map_err(mlua::Error::external)?;lua.to_value(&value)
            }).unwrap()).unwrap();
            h.set("encode",lua.create_function(|lua,value:mlua::Value| {
                let value:serde_json::Value=lua.from_value(value)?;
                serde_json::to_string(&value).map_err(mlua::Error::external)
            }).unwrap()).unwrap();
            super::load_command_helpers(&lua);
            lua.load(include_str!("../../lua/verify.lua")).exec().unwrap();
            let tools = include_str!("../../lua/tools.lua");
            lua.load(tools.split("-- Optional source verification").next().unwrap()).exec().unwrap();
            lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
            let args=if tool=="exec" {json!({"argv":["cargo","test"]})} else {json!({"check_argv":["cargo","test"]})};
            lua.globals().set("args",args.to_string()).unwrap();lua.globals().set("tool",tool).unwrap();
            lua.globals().set("depth",depth).unwrap();
            lua.globals().set("scenario",scenario).unwrap();
            let result:serde_json::Value=lua.from_value(lua.load(r#"
              local state={id='dependency',depth=depth,finish_status='blocked'}
              local function emit(result)
                if tool~='exec' then result=hrns.encode({check_result=result}) end
                for _,fn in ipairs(hrns.hooks.tool_end) do fn({name=tool,arguments=args,result=result},state) end
              end
              local function notice()
                for _,fn in ipairs(hrns.hooks.before_finish) do
                  local text=fn(state)
                  if text and text:find('unavailable selected dependency',1,true) then
                    assert(text:find('Do not enable network access',1,true));return true
                  end
                end
                return false
              end
              local failure='exit_code=101 timed_out=false truncated=false\nstderr:\nerror: no matching package named `missing` found'
              if scenario=='sandbox' then failure=failure..'\nsandbox_note: denied by parent' end
              if scenario=='success' then failure=failure:gsub('exit_code=101','exit_code=0') end
              if scenario=='other' then failure='exit_code=101 timed_out=false truncated=false\nerror: type mismatch' end
              if scenario=='timeout' then failure=failure:gsub('timed_out=false','timed_out=true') end
              if scenario=='clipped' then failure=failure:gsub('truncated=false','truncated=true') end
              emit(failure)
              if scenario=='cleared' then emit('exit_code=0 timed_out=false truncated=false\n') end
              local first,second=notice(),notice()
              return {first=first,second=second,status=state.finish_status}
            "#).eval::<mlua::Value>().unwrap()).unwrap();
            assert_eq!(result,json!({"first":expected && scenario=="missing","second":false,"status":"blocked"}),"tool={tool}, task={task}, read_only={readonly}, scenario={scenario}");
            }
        }
    }

    #[test]
    fn parent_wall_advice_preserves_truthful_partial_and_does_not_repeat_a_nudge() {
        let lua=Lua::new();
        lua.load(r#"
          budget={requests_remaining=50,token_threshold_remaining=100000}
          host={preset='full',coding_agent=true,task_mode=false,
            budget_status=function()return budget end}
          hrns={config={context_bytes=131072,max_total_tokens=100000},tools={},hooks={}}
          hrns.array=function(v)return v end
          hrns.object=function()return {} end
          hrns.tool=function(v)hrns.tools[v.name]=v end
          hrns.prompt=hrns.prompt or function() end
          hrns.prompt=function() end
          hrns.on=function(name,fn)
            hrns.hooks[name]=hrns.hooks[name] or {}
            table.insert(hrns.hooks[name],fn)
          end
          hrns.save=function()end
          hrns.emit=function()end
          hrns.encode=function()return '[]' end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        super::load_command_helpers(&lua);
        crate::runtime::tests::load_input_helpers(&lua);
        lua.load(include_str!("../../lua/model.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/budget_guidance.lua")).exec().unwrap();
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:serde_json::Value=lua.from_value(lua.load(r#"
          hrns.work_progress_feedback=nil
          local function trial(ms,task)
            budget.wall_time_remaining_ms=ms
            host.task_mode=task
            local state={id='wall',depth=0,chose_partial=true,finish_status='partial',
              plan={{id='remaining',status='pending'}},
              messages={{role='system',content='system'},{role='user',content='goal'}}}
            local request={messages=state.messages}
            hrns.with_budget(request,state)
            local advice=false
            for _,msg in ipairs(request.messages) do
              if msg.content:find('Parent-reported wall time',1,true) then advice=true end
            end
            local deferred=false
            for _,fn in ipairs(hrns.hooks.before_finish) do
              local text=fn(state)
              if type(text)=='string' and text:find('You chose to finish as partial',1,true) then deferred=true end
            end
            assert(state.finish_status=='partial')
            assert(state.plan[1].status=='pending')
            return {advice=advice,deferred=deferred}
          end
          return {absent=trial(nil,false),long=trial(30001,false),
            closing=trial(30000,false),expired=trial(0,false),task=trial(1000,true)}
        "#).eval::<mlua::Value>().unwrap()).unwrap();
        assert_eq!(result,json!({"absent":{"advice":false,"deferred":true},
            "long":{"advice":false,"deferred":true},
            "closing":{"advice":true,"deferred":false},
            "expired":{"advice":true,"deferred":false},
            "task":{"advice":false,"deferred":false}}));
    }

    #[test]
    fn full_keeps_edit_tools_until_one_measured_final_request_remains() {
        let lua=Lua::new();
        lua.load(r#"
          host={preset='full',coding_agent=true,task_mode=false}
          hrns={config={context_bytes=131072,max_total_tokens=110000},tools={
            edit={finish_bookkeeping=false},plan={finish_bookkeeping=true}}}
          hrns.array=function(value) return value end
          hrns.object=function() return {} end
          hrns.tool=function() end
          hrns.prompt=hrns.prompt or function() end
          hrns.on=function() end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "full");
        crate::runtime::tests::load_command_helpers(&lua);
        lua.load(include_str!("../../lua/workflow.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local h=hrns
          local function offered(remaining,requests)
            local request={tools={{['function']={name='edit'}},{['function']={name='plan'}}}}
            h.return_tools(request,{depth=0,plan={{id='impl',status='in_progress'}}},
              {requests_remaining=requests,token_threshold_remaining=remaining,
               last_measured_input_tokens=14361})
            return #request.tools
          end
          return {edit_window=offered(23000,11),final_reserve=offered(15000,10),
            last_request=offered(23000,1)}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result,json!({"edit_window":2,"final_reserve":1,"last_request":1}));
    }

    #[test]
    fn read_only_research_returns_to_parent_at_its_token_limit() {
        let lua=Lua::new();
        let host=lua.create_table().unwrap();
        host.set("config",lua.to_value(&json!({"context_bytes":16384,
            "tool_output_bytes":4096,"max_total_tokens":200000,"max_tool_calls":4})).unwrap()).unwrap();
        host.set("array",lua.create_function(|lua,():()|lua.create_table()).unwrap()).unwrap();
        host.set("json_encode",lua.create_function(|_,_:mlua::Value|Ok("{}".to_owned())).unwrap()).unwrap();
        host.set("json_decode",lua.create_function(|lua,_:String|lua.create_table()).unwrap()).unwrap();
        host.set("check",lua.create_function(|_,()|Ok(())).unwrap()).unwrap();
        lua.globals().set("host",host).unwrap();
        lua.load(include_str!("../../lua/core.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
            local h=hrns
            local calls, stopped,spent=0,false,10000
            host.budget_status=function() return {worker_tokens=spent} end
            h.save=function() end
            h.emit=function(_,event) if event.type=='subagent_token_limit' then stopped=event.tokens end end
            h.schemas=function() return {} end
            h.model=function()
              calls=calls+1;spent=spent+2500
              return {tokens=spent,finish_reason='tool_calls',message={tool_calls={{
                id='one', ['function']={name='read',arguments='{}'}}}}}
            end
            h.execute=function() return 'ok',false end
            h.tools.read={finish_bookkeeping=false}
            local text=h.agent({id='research',messages={}}, {read=true},5,2000)
            return {calls=calls,stopped=stopped,text=text}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result["calls"],1);
        assert_eq!(result["stopped"],2500);
        assert!(result["text"].as_str().unwrap().contains("incomplete"));
    }

    #[test]
    fn research_tool_defaults_to_one_fifth_and_accepts_explicit_ceiling() {
        let lua=Lua::new();
        lua.load(r#"
          host={}; hrns={config={max_subagents=4,max_total_tokens=200000,subagent_turns=20}}
          local h=hrns
          h.object=function() return {} end
          h.tool=function(spec) h.research=spec end
          h.prompt=h.prompt or function() end
          h.new_state=function(id) return {id=id,messages={}} end
          h.system_prompt=function() return 'system' end
          h.save=function() end
          h.emit=function() end
          h.agent=function(_,_,_,limit) return limit end
        "#).exec().unwrap();
        super::load_test_policy(&lua, "minimum");
        crate::runtime::tests::load_input_helpers(&lua);
        let result:mlua::Value=lua.load(include_str!("../../lua/subagent.lua")).exec()
            .and_then(|()|lua.load(r#"
              local ctx={depth=0,state={id='parent'}}
              local default=hrns.research.run({task='inspect'},ctx)
              local explicit=hrns.research.run({task='inspect',max_tokens=70000},ctx)
              return {default=default.token_limit,explicit=explicit.token_limit}
            "#).eval()).unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result["default"],40000);
        assert_eq!(result["explicit"],70000);
    }

    #[test]
    fn exhausted_native_broker_returns_partial_without_another_model_call() {
        for halted in [false,true] {
            let lua=Lua::new();
            let host=lua.create_table().unwrap();
            host.set("config",lua.to_value(&json!({"context_bytes":16384,
                "tool_output_bytes":4096,"max_total_tokens":200000})).unwrap()).unwrap();
            host.set("array",lua.create_function(|lua,():()|lua.create_table()).unwrap()).unwrap();
            host.set("json_encode",lua.create_function(|_,_:mlua::Value|Ok("{}".to_owned())).unwrap()).unwrap();
            host.set("json_decode",lua.create_function(|lua,_:String|lua.create_table()).unwrap()).unwrap();
            host.set("check",lua.create_function(|_,()|Ok(())).unwrap()).unwrap();
            host.set("budget_status",lua.create_function(move |lua,()|lua.to_value(&json!({
                "broker_requests_remaining":4,"broker_token_threshold_remaining":if halted {50000} else {0},
                "broker_halted":halted}))).unwrap()).unwrap();
            lua.globals().set("host",host).unwrap();
            lua.load(include_str!("../../lua/core.lua")).exec().unwrap();
            let result:mlua::Value=lua.load(r#"
              local h=hrns
              local calls,stopped,done=0,false,nil
              h.save=function() end
              h.emit=function(_,event)
                if event.type=='broker_budget_stop' then stopped=true end
                if event.type=='done' then done=event end
              end
              h.model=function() calls=calls+1;error('unexpected model call') end
              local state={id='main',messages={},completed=false}
              local text=h.agent(state,nil,4)
              return {calls=calls,stopped=stopped,text=text,done=done,completed=state.completed}
            "#).eval().unwrap();
            let result:serde_json::Value=lua.from_value(result).unwrap();
            assert_eq!(result["calls"],0);
            assert_eq!(result["stopped"],true);
            assert_eq!(result["done"]["status"],"partial");
            assert_eq!(result["done"]["source"],"budget");
            assert_eq!(result["done"]["reason_code"],if halted {"admission_halted"} else {"quota_exhausted"});
            assert_eq!(result["text"].as_str().unwrap().contains("budget exhausted"),!halted);
            assert_eq!(result["completed"],false);
            assert!(result["text"].as_str().unwrap().contains("incomplete or unverified"));
        }
    }

    #[test]
    fn broker_refusal_during_model_request_saves_partial_instead_of_crashing() {
        let lua=Lua::new();
        let host=lua.create_table().unwrap();
        host.set("preset","full").unwrap();host.set("coding_agent",true).unwrap();
        host.set("task_mode",false).unwrap();
        host.set("config",lua.to_value(&json!({"context_bytes":16384,
            "tool_output_bytes":4096,"max_total_tokens":70000,"max_retries":0})).unwrap()).unwrap();
        host.set("array",lua.create_function(|lua,():()|lua.create_table()).unwrap()).unwrap();
        host.set("json_encode",lua.create_function(|lua,value:mlua::Value| {
            let json:serde_json::Value=lua.from_value(value)?;
            serde_json::to_string(&json).map_err(mlua::Error::external)
        }).unwrap()).unwrap();
        host.set("json_decode",lua.create_function(|lua,value:String| {
            let json:serde_json::Value=serde_json::from_str(&value).map_err(mlua::Error::external)?;
            lua.to_value(&json)
        }).unwrap()).unwrap();
        host.set("check",lua.create_function(|_,()|Ok(())).unwrap()).unwrap();
        host.set("budget_status",lua.create_function(|lua,()|lua.to_value(&json!({
            "requests_remaining":4,"token_threshold_remaining":50000,
            "broker_requests_remaining":4,"broker_token_threshold_remaining":50000}))).unwrap()).unwrap();
        host.set("complete",lua.create_function(|lua,()|lua.to_value(&json!({
            "error":{"kind":"budget","message":"input admission refused","retryable":false}}))).unwrap()).unwrap();
        lua.globals().set("host",host).unwrap();
        lua.load(include_str!("../../lua/core.lua")).exec().unwrap();
        crate::runtime::tests::load_command_helpers(&lua);
        crate::runtime::tests::load_input_helpers(&lua);
        lua.load(include_str!("../../lua/model.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local h=hrns
          local saved,stopped,done=false,false,nil
          h.save=function() saved=true end
          h.emit=function(_,event)
            if event.type=='broker_budget_stop' then stopped=true end
            if event.type=='done' then done=event end
          end
          h.schemas=function() return {} end
          local state={id='main',depth=0,messages={{role='system',content='work'},
            {role='user',content='edit source'}}}
          local text=h.agent(state,nil,4)
          return {saved=saved,stopped=stopped,done=done,text=text}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        assert_eq!(result["saved"],true);
        assert_eq!(result["stopped"],true);
        assert_eq!(result["done"]["status"],"partial");
        assert_eq!(result["done"]["source"],"budget");
        assert_eq!(result["done"]["reason_code"],"admission_refused");
        assert!(!result["text"].as_str().unwrap().contains("budget exhausted"));
        assert!(!result["text"].as_str().unwrap().contains("input admission refused"));
    }

    #[test]
    fn new_full_invocation_resets_reply_limits_without_clearing_pending_source_check() {
        let lua=Lua::new();
        let host=lua.create_table().unwrap();
        host.set("config",lua.to_value(&json!({"context_bytes":16384,
            "tool_output_bytes":4096,"max_total_tokens":200000})).unwrap()).unwrap();
        host.set("array",lua.create_function(|lua,():()|lua.create_table()).unwrap()).unwrap();
        host.set("json_encode",lua.create_function(|_,_:mlua::Value|Ok("{}".to_owned())).unwrap()).unwrap();
        host.set("json_decode",lua.create_function(|lua,_:String|lua.create_table()).unwrap()).unwrap();
        host.set("load",lua.create_function(|_,_:String|Ok(true)).unwrap()).unwrap();
        host.set("session","main").unwrap();
        lua.globals().set("host",host).unwrap();
        lua.load(include_str!("../../lua/core.lua")).exec().unwrap();
        let result:mlua::Value=lua.load(r#"
          local h=hrns
          local state={messages={{role='system',content='system'}},length_retries=3,
            cut_replies=2,oversized_replies=2,finish_deferrals=2}
          h.load_state=function() return state end
          h.save=function() end
          h.emit=function() end
          h.schemas=function() return {} end
          h.agent=function(s)
            return {length=s.length_retries,cut=s.cut_replies,
              oversized=s.oversized_replies,deferrals=s.finish_deferrals,
              pending_check=s.source_edit_needs_explicit_finish}
          end
          local first=h.run('Start work')
          state.length_retries=3;state.cut_replies=2;state.oversized_replies=2
          state.finish_deferrals=2;state.source_edit_needs_explicit_finish=true
          local resumed=h.resume()
          return {first=first,resumed=resumed}
        "#).eval().unwrap();
        let result:serde_json::Value=lua.from_value(result).unwrap();
        for invocation in ["first","resumed"] {
            assert_eq!(result[invocation]["length"],0);
            assert_eq!(result[invocation]["cut"],0);
            assert_eq!(result[invocation]["oversized"],0);
            assert_eq!(result[invocation]["deferrals"],0);
        }
        assert_eq!(result["resumed"]["pending_check"],true);
    }
}

/// Each file's command policy, evaluated on the same argv. Expected values were
/// first confirmed against the classifiers before they shared `h.argv_name`.
mod command_classification_tests {
    use mlua::{Function, Lua};

    fn slice(source: &str, start: &str) -> String {
        let from = source.find(start).expect("classifier source");
        let end = source[from..].find("\nend\n").expect("classifier end");
        source[from..from + end + 5].to_owned()
    }

    fn classifiers(lua: &Lua) -> [Function; 5] {
        let source_gate = include_str!("../../lua/source_gate.lua");
        let helpers = super::command_helpers();
        let chunk = format!("h = {{ decode = function(value) return value end }}\n{helpers}{}{}{}{}{}{}
            return possible_command_edit_, static_command_, h.check_command,
              function(argv) return source_check_command({{ argv = argv }}) end,
              function(argv) return node_checked_path({{ argv = argv }}) ~= nil end",
            slice(include_str!("../../lua/verify.lua"), "local function possible_command_edit")
                .replace("local function possible_command_edit", "local function possible_command_edit_"),
            slice(include_str!("../../lua/workflow.lua"), "local function static_command")
                .replace("local function static_command", "local function static_command_"),
            slice(include_str!("../../lua/boost.lua"), "local runners"),
            slice(source_gate, "local function source_check_families"),
            slice(source_gate, "local function source_check_command"),
            slice(source_gate, "local function node_checked_path"));
        let (a, b, c, d, e) = lua.load(&chunk).eval().expect("classifiers load");
        [a, b, c, d, e]
    }

    #[test]
    fn classification_table_is_stable() {
        // argv, then: may edit, static check, boost check, source check, node syntax check.
        let table = [
            (r#"{"/usr/bin/python3","x.py"}"#, [true, false, true, true, false]),
            (r#"{"python3","-c","1"}"#, [true, false, true, false, false]),
            (r#"{"cargo","test"}"#, [false, false, true, true, false]),
            (r#"{"cargo","fmt"}"#, [true, false, true, false, false]),
            (r#"{"cargo","check"}"#, [false, true, true, true, false]),
            (r#"{"rustc","a.rs"}"#, [false, true, true, false, false]),
            (r#"{"rustc","--version","a.rs"}"#, [false, false, true, false, false]),
            (r#"{"node","--check","a.js"}"#, [true, true, true, false, true]),
            (r#"{"sed","-i","s/a/b/","f"}"#, [true, false, false, false, false]),
            (r#"{"/bin/sh","-c","cargo test > out"}"#, [true, false, true, false, false]),
            (r#"{"zsh","-c","sed -i x y"}"#, [true, false, false, false, false]),
            (r#"{"bash","-c","ls"}"#, [false, false, false, false, false]),
            (r#"{"bash","run.sh"}"#, [false, false, true, false, false]),
            (r#"{"perl","-i","x"}"#, [true, false, false, false, false]),
            (r#"{"git","checkout","x"}"#, [true, false, false, false, false]),
            (r#"{"pytest"}"#, [false, false, true, true, false]),
            (r#"{"pytest","--co"}"#, [false, false, true, false, false]),
            (r#"{"go","test"}"#, [false, false, true, true, false]),
            (r#"{"/"}"#, [false, false, false, false, false]),
            (r#"{1}"#, [false, false, false, false, false]),
        ];
        let lua = Lua::new();
        let functions = classifiers(&lua);
        for (argv, expected) in table {
            let value: mlua::Value = lua.load(argv).eval().unwrap();
            let actual = functions.each_ref().map(|function| function.call::<bool>(value.clone()).unwrap());
            assert_eq!(actual, expected, "{argv}");
        }
    }

    #[test]
    fn rust_test_receipts_reject_ambiguous_builds_and_incomplete_results() {
        let lua=Lua::new();
        let source=include_str!("../../lua/source_gate.lua");
        for (argv,expected) in [
            (r#"{'rustc','--test','check.rs','--emit=link,dep-info','-o','./test-bin'}"#,true),
            (r#"{'rustc','--test','check.rs','--emit=dep-info,link','-o','test-bin'}"#,true),
            (r#"{'rustc','--test','check.rs','-o','test-bin'}"#,false),
            (r#"{'rustc','check.rs','--emit=link,dep-info','-o','test-bin'}"#,false),
            (r#"{'rustc','--test','check.rs','--version','--emit=link,dep-info','-o','test-bin'}"#,false),
            (r#"{'rustc','--test','check.rs','--emit=metadata','-o','test-bin'}"#,false),
            (r#"{'rustc','--test','check.rs','--emit=link,dep-info','--emit=link','-o','test-bin'}"#,false),
            (r#"{'rustc','--test','check.rs','--emit=link,dep-info','-o','../test-bin'}"#,false),
            (r#"{'sh','-c','rustc --test check.rs --emit=link,dep-info -o test-bin'}"#,false),
        ] {
            // Local helpers deliberately stay private; evaluate the probe in the same chunk.
            let observed:bool=lua.load(format!("h={{}}\n{}{}{}\nreturn rust_test_output({argv})~=nil",
                super::command_helpers(),slice(source,"local function rust_workspace_path"),slice(source,"local function rust_test_output"))).eval().unwrap();
            assert_eq!(observed,expected,"{argv}");
        }
        let result=lua.load(format!("{}\nreturn rust_passed_tests",slice(source,"local function rust_passed_tests"))).eval::<Function>().unwrap();
        use mlua::LuaSerdeExt;
        for (stdout,truncated,unknown,exit,timed_out,expected) in [
            ("test result: ok. 1 passed; 0 failed; 0 ignored;",false,false,0,false,true),
            ("test result: ok. 0 passed; 0 failed; 0 ignored;",false,false,0,false,false),
            ("test result: FAILED. 0 passed; 1 failed;",false,false,101,false,false),
            ("test result: ok. 1 passed; 0 failed;",true,false,0,false,false),
            ("test result: ok. 1 passed; 0 failed;",false,true,0,false,false),
            ("test result: ok. 1 passed; 0 failed;",false,false,0,true,false),
            ("test result: ok. 1 passed; 0 failed;\ntest result: ok. 0 passed; 0 failed;",false,false,0,false,false),
        ] {
            let value=lua.to_value(&serde_json::json!({"stdout":stdout,"truncated":truncated,
                "outcome_unknown":unknown,"exit_code":exit,"timed_out":timed_out})).unwrap();
            assert_eq!(result.call::<Option<u64>>(value).unwrap().is_some(),expected,"{stdout}");
        }
    }

    #[test]
    fn fixture_failure_advice_is_once_only_and_does_not_verify_source() {
        let lua=Lua::new();
        let code=slice(include_str!("../../lua/source_gate.lua"),"local function fixture_exhaustion_note");
        let observed:(bool,bool,bool,bool)=lua.load(format!(r#"{code}
          local state={{source_edit_needs_check=true}}
          local ordinary=fixture_exhaustion_note({{exit_code=1,stderr='another failure'}},state)
          local success=fixture_exhaustion_note({{exit_code=0,stdout='offline fixture exhausted'}},state)
          local first=fixture_exhaustion_note({{exit_code=101,stderr='offline fixture exhausted'}},state)
          local again=fixture_exhaustion_note({{exit_code=101,stderr='offline fixture exhausted'}},state)
          return ordinary=='',success=='',#first>0 and again=='',state.source_edit_needs_check
        "#)).eval().unwrap();
        assert_eq!(observed,(true,true,true,true));
    }
}

#[cfg(feature = "full")]
#[test]
fn native_goal_claim_requires_a_clean_invocation_unique_json_and_fresh_revision() {
    static STOP: AtomicBool=AtomicBool::new(false);
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let root=directory.0.join("workspace");std::fs::create_dir(&root).unwrap();
    let plugin=directory.0.join("goal.lua");std::fs::write(&plugin,include_str!("../../examples/goal.lua")).unwrap();
    let fixture=directory.0.join("fixture.json");
    std::fs::write(&fixture,serde_json::to_vec(&json!([{"role":"assistant","content":null,
        "tool_calls":[{"id":"finish","type":"function","function":{"name":"plan",
            "arguments":"{\"finish\":\"Verified synthetic observation.\"}"}}]}])).unwrap()).unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=root.clone();args.preset="full".into();args.session="goal".into();args.fixture=Some(fixture);
    args.plugin.push(plugin);args.extensions=Some(vec!["workflow".into()]);
    let runtime=Runtime::new(&args,Config::load(&args).unwrap(),&STOP).unwrap();
    assert!(runtime.goal_claim("Build and verify.",0).is_err());
    runtime.run("Build and verify.").unwrap();
    let claim=runtime.goal_claim("Build and verify.",0).unwrap();
    assert_eq!(claim.lifecycle,crate::goal::Lifecycle::Completed);
    assert_eq!(claim.revision,1);
    assert!(runtime.goal_claim("Another objective.",0).is_err());
    assert!(runtime.goal_claim("Build and verify.",1).is_err());
    let path=root.join(".hrns/goal.json");let original=std::fs::read_to_string(&path).unwrap();
    let duplicate=original.replacen('{',"{\"id\":\"goal\",",1);
    std::fs::write(&path,duplicate).unwrap();
    assert!(runtime.goal_claim("Build and verify.",0).unwrap_err().to_string().contains("duplicate"));
    std::fs::write(&path,original).unwrap();
    runtime.lua.load("hrns.on('before_request',function() error('injected invocation failure') end)").exec().unwrap();
    assert!(runtime.run("Continue the existing task.").is_err());
    assert!(runtime.goal_claim("Build and verify.",0).unwrap_err().to_string().contains("did not return"));
}


#[cfg(feature = "full")]
#[test]
fn native_goal_envelope_is_parent_bound_and_clamps_worker_wall_without_new_grants() {
    static STOP:AtomicBool=AtomicBool::new(false);
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=directory.0.clone();args.preset="full".into();args.session="envelope".into();
    let runtime=Runtime::new(&args,Config::load(&args).unwrap(),&STOP).unwrap();
    runtime.lua.load("host.budget_status=function() return {requests_remaining=3,token_threshold_remaining=400,wall_time_remaining_ms=5000} end").exec().unwrap();
    let now=std::time::Instant::now();
    for (iteration,max,worker,total) in [(0,4,60,900),(5,4,60,900),(1,4097,60,900),(1,4,901,900)] {
        assert!(runtime.enable_goal_policy(now+std::time::Duration::from_secs(worker),now+std::time::Duration::from_secs(total),iteration,max).is_err());
    }
    assert!(runtime.lua.load("return host.native_goal_budget==nil and hrns.tools.goal==nil").eval::<bool>().unwrap());
    runtime.enable_goal_policy(now+std::time::Duration::from_secs(60),now+std::time::Duration::from_secs(900),4,4).unwrap();
    runtime.lua.load(r#"
        local first=host.native_goal_budget()
        assert(first.goal_iteration==4 and first.goal_iterations_remaining==0)
        first.goal_iteration=999
        local second=host.native_goal_budget()
        assert(second.goal_iteration==4 and second.goal_iterations_remaining==0)
        assert(second.wall_time_remaining_ms<=first.wall_time_remaining_ms)
        assert(second.goal_wall_time_remaining_ms<=first.goal_wall_time_remaining_ms)
        local budget=host.budget_status()
        assert(budget.requests_remaining==3 and budget.token_threshold_remaining==400)
        assert(budget.wall_time_remaining_ms<=5000 and budget.goal_wall_time_remaining_ms>5000)
        assert(budget.goal_iteration==4 and budget.goal_iterations_remaining==0)
    "#).exec().unwrap();
}

#[cfg(feature = "full")]
#[test]
fn native_goal_guidance_refreshes_on_real_envelope_changes_or_eviction_not_every_request() {
    static STOP:AtomicBool=AtomicBool::new(false);
    let directory=crate::supervisor::scoped::Directory::new().unwrap();
    let mut args=Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root=directory.0.clone();args.preset="full".into();args.session="envelope".into();
    let runtime=Runtime::new(&args,Config::load(&args).unwrap(),&STOP).unwrap();
    let now=std::time::Instant::now();
    runtime.enable_goal_policy(now+std::time::Duration::from_secs(60),now+std::time::Duration::from_secs(900),1,2).unwrap();
    runtime.lua.load(r#"
        local h=hrns
        local callback=h.hooks.before_request[#h.hooks.before_request]
        local iteration,remaining,wall=1,1,900000
        local calls,saved=0,0
        host.native_goal_budget=function()
            calls=calls+1
            return {goal_iteration=iteration,goal_iterations_remaining=remaining,goal_wall_time_remaining_ms=wall}
        end
        h.save=function() saved=saved+1 end
        local state={id='fixture',depth=0,messages={{role='user',content='Original goal'}}}
        local function request()
            local messages={}
            for _,message in ipairs(state.messages) do messages[#messages+1]=message end
            messages[#messages+1]={role='system',content='Transient goal state'}
            return {messages=messages}
        end
        local first=request();callback(first,state)
        assert(saved==1 and #state.messages==2 and #first.messages==3)
        assert(first.messages[2]==state.messages[2] and first.messages[3].content=='Transient goal state')
        local prefix=h.encode(state.messages)
        callback(request(),state)
        assert(saved==1 and h.encode(state.messages)==prefix)
        state.messages={state.messages[1]} -- memory compaction evicted the note
        callback(request(),state)
        assert(saved==2 and #state.messages==2)
        wall=60000;callback(request(),state)
        assert(saved==3 and state.messages[3].content:find('at most 60 seconds',1,true))
        wall=59000;callback(request(),state);assert(saved==3)
        iteration,remaining=2,0;callback(request(),state)
        assert(saved==4 and state.messages[4].content:find('final admitted iteration',1,true))
        assert(state.messages[4].content:find('Do not skip checks or invent completion',1,true))
        local before=calls;callback({messages={}}, {depth=1,messages={}})
        assert(calls==before and saved==4)
        assert(state.messages[1].role=='user' and state.messages[1].content=='Original goal')
    "#).exec().unwrap();
}

#[cfg(feature = "standard")]
#[test]
fn signed_compaction_requires_explicit_retention_and_removes_entire_native_tail() {
    let lua=Lua::new();
    let api=lua.create_table().unwrap();
    api.set("encode",lua.create_function(|lua,value:mlua::Value| {
        serde_json::to_string(&lua.from_value::<Value>(value)?).map_err(mlua::Error::external)
    }).unwrap()).unwrap();
    api.set("decode",lua.create_function(|lua,text:String| {
        lua.to_value(&serde_json::from_str::<Value>(&text).map_err(mlua::Error::external)?)
    }).unwrap()).unwrap();
    lua.globals().set("hrns",api).unwrap();
    lua.load(r#"
      host={preset='standard',coding_agent=true}
      hrns.config={context_bytes=16384}
      hrns.array=function(v) return v end
      hrns.truncate=function(v,n) return v:sub(1,n) end
      hrns.utf8_prefix=hrns.truncate
      saves,calls=0,0
      hrns.save=function() saves=saves+1 end
      emissions={}
      hrns.emit=function(_,event) emitted=event;table.insert(emissions,event) end
      hrns.model=function(_,request)
        calls=calls+1
        assert(not request.messages[1]._hrns_responses_output)
        requested_summary_bytes=tonumber(request.messages[1].content:match('within (%d+) UTF%-8 bytes'))
        assert(requested_summary_bytes and requested_summary_bytes>128 and requested_summary_bytes<hrns.config.context_bytes/4)
        return {message={content='Unverified history: file was read; work remains.'},requests=1,tokens=4,
          usage={input_tokens=1,output_tokens=3,total_tokens=4}}
      end
      state={system='current rules',messages={
        {role='system',content='old rules'},
        {role='user',content='Complete original task',_hrns_original_input=true,_hrns_user_text_span={0,22}},
        {role='assistant',content='Old answer',_hrns_responses_output={{
          type='reasoning',_hrns_anthropic_block={block={type='thinking',signature='opaque signature',thinking='old thought'}}}}},
        {role='user',content='Continue with writable tools',_hrns_original_input=true,_hrns_user_text_span={0,28}}
      }}
      original=hrns.encode(state.messages)
    "#).exec().unwrap();
    crate::runtime::tests::load_input_helpers(&lua);
    load_test_policy(&lua, "standard");
    lua.load(include_str!("../../lua/compaction.lua")).exec().unwrap();
    lua.load(r#"
      local ok,why=pcall(hrns.compact,state)
      assert(not ok and tostring(why):find('explicit /compact',1,true))
      assert(hrns.encode(state.messages)==original and calls==0 and saves==0)
      ok,why=pcall(hrns.compact,state,nil,{explicit=true})
      assert(not ok and tostring(why):find('recoverable_compaction=true',1,true))
      assert(hrns.encode(state.messages)==original and calls==0 and saves==0)
      host.history_save=function() error('quota exhausted') end
      host.history_commit=function() error('must not commit') end
      ok,why=pcall(hrns.compact,state,nil,{explicit=true})
      assert(not ok and tostring(why):find('quota exhausted',1,true))
      assert(hrns.encode(state.messages)==original and calls==0 and saves==0)
      host.history_save=function(text)
        assert(text==original) -- Includes original system and opaque tail, without projection.
        archived=text
        return {id=string.rep('a',64),stored_bytes=#text}
      end
      host.history_commit=function(id,summary,roots)
        assert(id==string.rep('a',64) and summary:find('signed native continuity ended',1,true))
        return {id=string.rep('b',64),roots={string.rep('b',64)}}
      end
      local successful_model=hrns.model
      hrns.model=function() calls=calls+1; return {message={content=''},requests=1,tokens=4} end
      ok,why=pcall(hrns.compact,state,nil,{explicit=true})
      assert(not ok and tostring(why):find('complete text-only summary',1,true))
      assert(hrns.encode(state.messages)==original and calls==1 and saves==0)
      calls=0; hrns.model=successful_model
      assert(hrns.compact(state,nil,{explicit=true})==true)
      assert(archived==original and calls==1 and saves==1)
      assert(state.messages[1].content=='current rules')
      assert(state.messages[#state.messages].content=='Continue with writable tools')
      for _,m in ipairs(state.messages) do
        assert(m._hrns_responses_output==nil and m.role~='tool')
      end
      assert(state.native_memory_transition.source_id==string.rep('a',64))
      assert(state.native_memory_transition.signed_continuity==false)
      assert(emitted.type=='compaction' and emitted.native_memory_transition and not emitted.usage)
      assert(emissions[#emissions-1].type=='compaction_inference' and emissions[#emissions-1].usage.total_tokens==4)

      state.messages=hrns.decode(original)
      local previous=state.native_memory_transition
      local original_save=hrns.save
      hrns.config.automatic_native_compaction=false
      local ok,why=pcall(hrns.auto_compact,state)
      assert(not ok and why.kind=='context_boundary_stop' and why.reason_code=='native_memory_transition_required')
      assert(hrns.encode(state.messages)==original)
      hrns.config.automatic_native_compaction=true
      calls=0
      host.history_save=function() error('storage failed') end
      ok,why=pcall(hrns.auto_compact,state)
      assert(not ok and why.reason_code=='native_memory_transition_failed' and calls==0)
      assert(hrns.encode(state.messages)==original)
      host.history_save=function(text) assert(text==original);return {id=string.rep('a',64),stored_bytes=#text} end
      local original_commit=host.history_commit
      host.history_commit=function() error('publication failed') end
      ok,why=pcall(hrns.auto_compact,state)
      assert(not ok and why.reason_code=='native_memory_transition_failed' and calls==1)
      assert(hrns.encode(state.messages)==original)
      host.history_commit=original_commit
      hrns.save=function() error('checkpoint failed') end
      ok,why=pcall(hrns.auto_compact,state)
      assert(not ok and why.reason_code=='native_memory_transition_failed')
      assert(hrns.encode(state.messages)==original and state.native_memory_transition==previous)
      hrns.save=original_save
      calls=0
      hrns.model=function() calls=calls+1;return {message={content=''},requests=1,tokens=4} end
      ok,why=pcall(hrns.auto_compact,state)
      assert(not ok and why.reason_code=='native_memory_transition_failed' and calls==1)
      assert(hrns.encode(state.messages)==original) -- No lossy fallback for native chains.
      hrns.model=successful_model
      assert(hrns.auto_compact(state)==true)
      assert(state.native_memory_transition.reason=='parent_automatic_compaction')
      assert(state.native_memory_transition.signed_continuity==false)
      assert(emitted.summary_body_budget_bytes==requested_summary_bytes)
      local previous_budget=requested_summary_bytes
      state.messages=hrns.decode(original)
      hrns.config.context_bytes=8192
      assert(hrns.auto_compact(state)==true)
      assert(requested_summary_bytes<previous_budget)
      assert(emitted.summary_body_budget_bytes==requested_summary_bytes)
    "#).exec().unwrap();
}

#[test]
fn automatic_native_compaction_requires_parent_retention_opt_in() {
    let mut config=Config::default();
    assert!(!config.automatic_native_compaction);
    assert_eq!(config.to_json()["automatic_native_compaction"],false);
    config.automatic_native_compaction=true;
    assert!(config.validate().unwrap_err().to_string().contains("requires recoverable_compaction"));
    config.recoverable_compaction=true;
    config.validate().unwrap();
    assert_eq!(config.to_json()["automatic_native_compaction"],true);
}

#[cfg(feature = "full")]
#[test]
fn core_resume_uses_saved_project_instructions_without_rereading_the_workspace() {
    static STOP: AtomicBool = AtomicBool::new(false);
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(["--profile", "core"].into_iter().map(str::to_owned))
        .unwrap().unwrap();
    args.root = directory.0.clone();
    let runtime = Runtime::new(&args, Config::load(&args).unwrap(), &STOP).unwrap();
    let reads: (u32, u32) = runtime.lua.load(r#"
        local reads = 0
        hrns.project_instructions = function()
            reads = reads + 1
            return 'Project instruction fixture.'
        end
        local initial = hrns.load_state()
        local first = reads
        hrns.save(initial)
        local resumed = hrns.load_state()
        assert(initial.system == resumed.system)
        return first, reads - first
    "#).eval().unwrap();
    assert_eq!(reads, (1, 0));
}

#[cfg(feature = "full")]
#[test]
fn core_session_uses_current_parent_policy_after_harness_change() {
    static STOP: AtomicBool = AtomicBool::new(false);
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(["--profile", "core"].into_iter().map(str::to_owned))
        .unwrap().unwrap();
    args.root = directory.0.clone();
    let runtime = Runtime::new(&args, Config::load(&args).unwrap(), &STOP).unwrap();
    runtime.lua.load(r#"
        hrns.project_instructions = function() return 'Saved workspace instruction.' end
        hrns.prompt{id='local_policy', text='Initial policy.'}
        hrns.save(hrns.load_state())
        hrns.project_instructions = function() error('unexpected workspace read') end
        hrns.prompts.local_policy = 'Replacement policy.'
        host.harness_revision = 'changed'
        local state = hrns.load_state()
        assert(state.system:find('Replacement policy.', 1, true))
        assert(not state.system:find('Initial policy.', 1, true))
        assert(state.system:find('Saved workspace instruction.', 1, true))
        assert(#state.messages == 1 and state.messages[1].content == state.system)
        hrns.save(state)
        hrns.prompts.local_policy = nil
        host.harness_revision = 'removed'
        state = hrns.load_state()
        assert(not state.system:find('Replacement policy.', 1, true))
        hrns.save(state)
        host.authority = function() return {access='full'} end
        state = hrns.load_state()
        assert(state.messages[1].content:find('access: full.', 1, true))
        hrns.save(state)
        host.authority = function() return {access='hermetic'} end
        state = hrns.load_state()
        assert(state.messages[1].content:find('access: hermetic.', 1, true))
        hrns.save(state)
        host.root = '/moved/workspace'
        state = hrns.load_state()
        assert(state.messages[1].content:find('Workspace: /moved/workspace;', 1, true))
        assert(state.system:find('Saved workspace instruction.', 1, true))
        local custom = hrns.new_state(host.session, state.system .. ' Custom parent policy.', false)
        hrns.save(custom)
        host.harness_revision = 'changed-again'
        assert(hrns.load_state().system == custom.system)
    "#).exec().unwrap();
}

#[cfg(feature = "full")]
#[test]
fn core_noop_edit_does_not_record_a_change_or_clear_a_failed_edit() {
    static STOP: AtomicBool = AtomicBool::new(false);
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(["--profile", "core", "--preset", "standard"].into_iter().map(str::to_owned))
        .unwrap().unwrap();
    args.root = directory.0.clone();
    let runtime = Runtime::new(&args, Config::load(&args).unwrap(), &STOP).unwrap();
    runtime.lua.load(r#"
        local args = {path='missing.rs', edits={{old='same',new='same'}}}
        local state = hrns.new_state(host.session)
        state.source_edit_failed_call = true
        state.source_edit_failed_paths = {['missing.rs']=true}
        local result = hrns.tools.edit.run(args, {state=state})
        local event = {type='tool_end',name='edit',arguments=hrns.encode(args),result=result}
        assert(result == 'edited missing.rs (0 replacements)')
        assert(not hrns.direct_change(event))
        hrns.emit(state, event)
        assert(state.source_edit_failed_call and state.source_edit_failed_paths['missing.rs'])
        assert(not state.source_edit_receipts and not state.source_edit_needs_check)
    "#).exec().unwrap();
}

#[cfg(feature = "standard")]
#[test]
fn turn_provenance_compaction_keeps_request_and_excludes_host_metadata() {
    let lua = Lua::new();
    lua.load(r#"
        host={}
        hrns={config={context_bytes=8192}}
        hrns.array=function(value) return value end
        hrns.utf8_prefix=function(value,limit) return value:sub(1,limit) end
        hrns.utf8_suffix=function(value,limit) return value:sub(-limit) end
        hrns.truncate=hrns.utf8_prefix
        hrns.save=function() end
        hrns.emit=function() end
    "#).exec().unwrap();
    let hrns: Table = lua.globals().get("hrns").unwrap();
    hrns.set("encode", lua.create_function(|lua, value: mlua::Value| {
        let value: Value = lua.from_value(value)?;
        serde_json::to_string(&value).map_err(mlua::Error::external)
    }).unwrap()).unwrap();
    load_input_helpers(&lua);
    load_test_policy(&lua, "minimum");
    lua.load(include_str!("../../lua/compaction.lua")).exec().unwrap();
    lua.load(r#"
        for _, failed in ipairs({false,true}) do
            local observed
            hrns.model=function(_,request)
                observed=request.messages[2].content
                if failed then return {error='fixture error'} end
                return {message={content='Summary'}}
            end
            local request={role='user',content='Rendered prompt',
                _hrns_user_text_span={0,0},_hrns_original_input='/server:greet UNUSED_ARGUMENT'}
            local state={messages={
                {role='system',content='rules'}, request,
                hrns.external_user('Continue the existing task.' .. string.rep('x',3000)),
            }}
            hrns.compact(state,8192)
            assert(observed:find('Rendered prompt',1,true))
            assert(not observed:find('UNUSED_ARGUMENT',1,true))
            assert(not observed:find('_hrns_user_text_span',1,true))
            assert(not state.messages[2].content:find('UNUSED_ARGUMENT',1,true))
            assert(state.messages[3]==request)
        end
    "#).exec().unwrap();
}

#[cfg(feature = "full")]
#[test]
fn turn_provenance_skill_pin_recall_and_rewind_keep_only_the_typed_input() {
    use crate::mcp_security::turn_handoff::{DeferredInput, DeferredTurn, Handoff};

    static STOP: AtomicBool = AtomicBool::new(false);
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = &directory.0;
    let skill = root.join(".agents/skills/provenance-demo");
    std::fs::create_dir_all(&skill).unwrap();
    std::fs::write(skill.join("SKILL.md"),
        "---\nname: provenance-demo\ndescription: Example.\n---\nExample skill body.\n").unwrap();
    std::fs::write(root.join("private.png"), [137, 80, 78, 71]).unwrap();
    let fixture = root.join("fixture.json");
    std::fs::write(&fixture, r#"[{"role":"assistant","content":"Done."}]"#).unwrap();
    let reference = "Look at @private.png";
    for (session, typed) in [("typed", true), ("attached", false)] {
        let original = if typed {
            format!("/skill provenance-demo {reference}")
        } else {
            "/skill provenance-demo use the attachment".into()
        };
        let attachment = if typed { "External data." } else { reference };
        let handoff = Handoff::create(root, session, DeferredTurn {
            original: Some(original.clone()),
            input: DeferredInput::Text { user: original.clone(), attachments: vec![attachment.into()] },
        }).unwrap();
        let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
        args.root = root.clone();
        args.session = session.into();
        args.preset = "full".into();
        args.fixture = Some(fixture.clone());
        args.turn_handoff = Some(handoff.nonce.clone());
        args.extensions = Some(vec!["skills".into()]);
        let config = Config::load(&args).unwrap();
        let mcp = std::sync::Arc::new(crate::mcp_client::McpConnectionManager::default());
        let input = crate::prepare_prompt(&mut args, &config, false, &mcp).unwrap().unwrap();
        let runtime = Runtime::with_mcp(&args, config, &STOP, mcp).unwrap();
        runtime.run_input(&input).unwrap();
        drop(runtime);
        let mut state = crate::storage::Storage::load_snapshot(root, session).unwrap().unwrap();
        assert_eq!(state["skills"]["pins"][0]["input"], original);
        assert!(state["messages"][1]["content"].as_str().unwrap().ends_with(attachment));
        let paths = crate::prompt_images::user_image_paths(&state);
        crate::turn_input::strip_metadata(&mut state);
        crate::prompt_images::attach(&mut state, root, false, paths);
        assert_eq!(state["messages"][1]["content"][1]["type"] == "input_image", typed);
        assert_eq!(crate::interactive::views::recall(root, session, None).unwrap(), [original.clone()]);
        assert_eq!(crate::rewind::rewind(root, session).unwrap(), original);
        assert!(crate::interactive::views::recall(root, session, None).unwrap().is_empty());
    }
}

#[cfg(feature = "full")]
#[test]
fn turn_provenance_steering_is_rewound_with_its_request_after_reload() {
    // Reopen the workspace twice without concurrent test forks inheriting file
    // descriptors or process-wide configuration changes from other tests.
    const ISOLATED: &str = "HRNS_TEST_STEERING_ISOLATED";
    if std::env::var_os(ISOLATED).is_none() {
        let home = crate::supervisor::scoped::Directory::new().unwrap();
        let thread = std::thread::current();
        let output = std::process::Command::new(std::env::current_exe().unwrap())
            .args(["--exact", thread.name().unwrap(), "--nocapture"])
            .env_clear()
            .env("HOME", &home.0)
            .env("TMPDIR", std::env::temp_dir())
            .env(ISOLATED, "1")
            .output()
            .unwrap();
        assert!(
            output.status.success()
                && String::from_utf8_lossy(&output.stdout).contains("steering rewind verified"),
            "{output:?}"
        );
        return;
    }
    static STOP: AtomicBool = AtomicBool::new(false);
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let root = &directory.0;
    let fixture = root.join("fixture.json");
    std::fs::write(&fixture, r#"[{"role":"assistant","content":"One."},{"role":"assistant","content":"Two."}]"#).unwrap();
    let mut args = Args::parse_from(std::iter::empty()).unwrap().unwrap();
    args.root = root.clone();
    args.preset = "full".into();
    args.fixture = Some(fixture);
    args.tui_ask_worker = true;
    let runtime = Runtime::new(&args, Config::load(&args).unwrap(), &STOP).unwrap();
    runtime.run("first request").unwrap();
    crate::steer::append(root, "main", "note on the second request").unwrap();
    runtime.run("second request").unwrap();
    assert!(crate::steer::take(root, "main").unwrap().is_empty());
    drop(runtime);
    let events = || crate::interactive::views::journal_tail(root, "main").unwrap().unwrap();
    assert!(events().iter().any(|row| row["type"] == "user_note"));
    assert_eq!(crate::rewind::rewind(root, "main").unwrap(), "second request");
    assert!(!events().iter().any(|row| row["type"] == "user_note"));
    assert_eq!(crate::interactive::views::recall(root, "main", None).unwrap(), ["first request"]);
    assert_eq!(crate::rewind::rewind(root, "main").unwrap(), "first request");
    assert!(crate::interactive::views::recall(root, "main", None).unwrap().is_empty());
    println!("steering rewind verified");
}

#[cfg(all(feature = "full", target_os = "macos"))]
#[test]
fn web_desktop_is_registered_only_in_the_granted_parent_runtime() {
    static STOP: AtomicBool = AtomicBool::new(false);
    let directory = crate::supervisor::scoped::Directory::new().unwrap();
    let mut args = Args::parse_from(["--preset","full","--extensions","+desktop_use","--access","full","-p","x"]
        .map(str::to_owned).into_iter()).unwrap().unwrap();
    args.root = directory.0.clone();
    args.web_worker = true;
    args.launched_by_hrns = true;
    args.tui_ask_worker = true;
    args.desktop_grant = Some(crate::desktop::WebGrant {
        parent: unsafe { libc::getppid() }, tailnet: false, deadline_ns: crate::desktop::clock_ns() + 10_000_000_000,
    });
    let config = Config { desktop_live_view:true, desktop_web_use:true, ..Default::default() };
    let tools = |a: &Args, only, image: Option<String>| {
        // Each build reopens the workspace the previous one just released.
        let runtime = crate::storage::tests::after_owner_drop(||
            Runtime::build(a, config.clone(), &STOP, only, image.clone(), RuntimeStartup::default()));
        runtime.tools().unwrap().to_string()
    };
    let web = tools(&args, false, None);
    assert!(web.contains("operate_desktop"));
    assert!(!web.contains("\"drive\"") && !web.contains("\"guide\""));
    assert!(!tools(&args, true, None).contains("operate_desktop"));
    assert!(!tools(&args, false, Some("image".into())).contains("operate_desktop"));
    args.desktop_grant = None;
    assert!(!tools(&args, false, None).contains("operate_desktop"));
}
