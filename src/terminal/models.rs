//! Terminal `/model` picker: connection, then a model of that connection, then effort.
use super::*;

pub(crate) const MODEL_ROUTE_TITLE: &str = "◆ hrns Full · モデル › 接続を選ぶ";

/// A connection offered in the first `/model` step.
#[derive(Clone)]
pub(super) struct ModelRoute {
    pub(super) choice: ConnectionChoice,
    /// Connection kind for the model list: `chatgpt`, `anthropic` (API key) or `claude-code`.
    pub(super) provider: &'static str,
    pub(super) label: String,
    pub(super) current: bool,
    pub(super) relogin: bool,
}

impl ModelRoute {
    pub(super) fn new(row: &AccountRow, choice: ConnectionChoice) -> Self {
        let provider = match &choice {
            ConnectionChoice::Account(account) if account.provider == "anthropic" => "anthropic",
            ConnectionChoice::Account(_) => "chatgpt",
            _ => "claude-code",
        };
        ModelRoute {choice, provider, label: format!("{} · {}", row.provider, row.name), current: row.current, relogin: row.relogin}
    }
    /// A typed model name can be applied here: Claude Code is only switched to from the list.
    pub(super) fn accepts_typed_name(&self) -> bool {
        self.current || matches!(self.choice, ConnectionChoice::Account(_))
    }
}

impl Tui {
    pub(super) fn choose_model(&mut self, selection: &str) -> Result<()> {
        for notice in self.conversation.choose_model(selection, &mut self.pending_connection)? {
            push(&mut self.log, notice);
        }
        Ok(())
    }

    /// Opens `/model`: the connection first unless a parent, broker or setting fixes it.
    pub(super) fn open_models(&mut self) {
        self.model_route = None;
        self.model_connection_view = None;
        if !self.connection_fixed() && let Ok(rows) = self.account_rows() && !rows.is_empty() {
            let selected = rows.iter().position(|(row, _)| row.current).unwrap_or(0);
            let names = aligned_account_rows(&rows.iter().map(|(row, _)| AccountRow {
                provider: row.provider, name: row.name.clone(), current: row.current, relogin: row.relogin,
            }).collect::<Vec<_>>());
            self.model_routes = rows.into_iter().map(|(row, choice)| ModelRoute::new(&row, choice)).collect();
            self.model_connection_view = Some(SessionView {names, selected});
            return;
        }
        self.show_models();
    }

    /// The model list of the chosen connection, or of the fixed connection.
    fn show_models(&mut self) {
        let current = self.conversation.args.model.clone().unwrap_or_else(|| self.conversation.broker_model.clone());
        self.conversation.config.model = current.clone();
        let mut names = match &self.model_route {
            Some(route) => {
                let (provider, own) = (route.provider, route.current);
                self.conversation.connection_model_names(provider, own)
            }
            None => self.conversation.model_names(true),
        };
        if !self.conversation.config.fixed_native_broker_policy() && self.model_route.as_ref().is_none_or(ModelRoute::accepts_typed_name) {
            names.push(String::new());
        }
        if names.is_empty() {
            push(&mut self.log, "この接続で選べるモデルがありません。");
            return;
        }
        let selected = names.iter().position(|model| *model == current).unwrap_or(0);
        self.model_view = Some(SessionView {selected, names});
    }

    pub(super) fn model_connection_event(&mut self, event: Event) -> Result<()> {
        let Some(view) = &mut self.model_connection_view else { return Ok(()) };
        if let Event::Key(key) = event && key.kind != KeyEventKind::Release {
            match key.code {
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down => view.selected = (view.selected + 1).min(view.names.len() - 1),
                KeyCode::Esc => { self.model_connection_view = None; self.model_route = None; }
                KeyCode::Enter => {
                    let Some(route) = self.model_routes.get(view.selected).cloned() else { return Ok(()) };
                    if route.relogin {
                        push(&mut self.log, "この接続は再ログインが必要です。/accounts から認証し直してください。");
                        return Ok(());
                    }
                    self.model_route = Some(route);
                    self.show_models();
                }
                _ => {}
            }
        }
        Ok(())
    }

    /// Switches to the connection chosen in the first step, just before its model is applied.
    fn switch_model_route(&mut self) -> Result<Vec<String>> {
        let Some(route) = self.model_route.take() else { return Ok(Vec::new()) };
        if route.current { return Ok(Vec::new()); }
        match route.choice {
            ConnectionChoice::Account(account) => {
                self.pending_connection = Some(account.id);
                Ok(Vec::new())
            }
            ConnectionChoice::Claude => {
                self.stop_connection_broker();
                crate::controller::connections::select_claude(&crate::interactive::connections::home()?)?;
                self.conversation.config.interactive_connection = Some("claude-code".into());
                self.pending_connection = None;
                Ok(vec!["接続アカウントを Claude Code に切り替えました。".into()])
            }
            _ => Ok(Vec::new()),
        }
    }

    fn close_model_picker(&mut self) {
        self.model_view = None;
        self.model_connection_view = None;
        self.model_route = None;
    }

    pub(super) fn select_effort(&mut self, model: String) {
        let (names, verified) = self.conversation.efforts(&model);
        let selected = names.iter().position(|level| level == self.conversation.current_effort()).unwrap_or(0);
        self.effort_view = Some((model, SessionView {names, selected}, verified));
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
                    let routed=self.model_route.as_ref().is_some_and(|route|!route.current);
                    let result=self.switch_model_route().and_then(|notices|{
                        for notice in notices {push(&mut self.log,notice);}
                        self.choose_model(&selection)
                    });
                    self.close_model_picker();
                    if let Err(error)=result {
                        if routed {self.pending_connection=None;}
                        push(&mut self.log,error.to_string());
                    }
                }
                _=>{}
            }
        }
        Ok(())
    }

    pub(super) fn model_event(&mut self, next_event: Event) -> Result<()> {
        let Some(view) = &mut self.model_view else { return Ok(()) };
        if let Event::Key(key) = &next_event && key.kind != KeyEventKind::Release {
            match key.code {
                // Back to the connection step when there was one; otherwise close.
                KeyCode::Esc => self.model_view=None,
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down => view.selected = (view.selected + 1).min(view.names.len() - 1),
                KeyCode::Enter => {
                    if view.names[view.selected].is_empty() {
                        self.input=Input::new("/model ".into());
                        if let Some(ModelRoute {choice: ConnectionChoice::Account(account), current: false, ..}) = &self.model_route {
                            self.pending_connection=Some(account.id.clone());
                        }
                        self.close_model_picker();
                        return Ok(());
                    }
                    let selected = view.names[view.selected].clone();
                    self.select_effort(selected);

                }
                _ => {},
            }
        }
        Ok(())
    }

}

#[cfg(test)]
fn account(id: &str, provider: &str) -> ConnectionChoice {
    ConnectionChoice::Account(crate::controller::connections::Account {
        id: id.into(), label: String::new(), provider: provider.into(), reauthentication_required: false,
    })
}

#[cfg(test)]
#[test]
fn the_chosen_connection_decides_which_models_are_offered_next() {
    let row = |provider: &'static str, current: bool| AccountRow {provider, name: "a@example.invalid".into(), current, relogin: false};
    let chatgpt = ModelRoute::new(&row("ChatGPT", false), account("1", "chatgpt"));
    let api = ModelRoute::new(&row("Anthropic API", true), account("legacy-api", "anthropic"));
    let claude = ModelRoute::new(&row("Claude Code", false), ConnectionChoice::Claude);
    assert_eq!([chatgpt.provider, api.provider, claude.provider], ["chatgpt", "anthropic", "claude-code"]);
    assert_eq!(chatgpt.label, "ChatGPT · a@example.invalid");
    // A typed name is applied through the account switch; Claude Code is chosen from its list.
    assert!(chatgpt.accepts_typed_name() && api.accepts_typed_name());
    assert!(!claude.accepts_typed_name());
    assert!(ModelRoute {current: true, ..claude}.accepts_typed_name());
}
