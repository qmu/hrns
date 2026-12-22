//! Terminal connection, model and effort pickers of `/model`.
use super::*;
use crate::interactive::connections::ModelRoute;

/// The first stage of `/model`. It stays under the model list so `Esc` returns to it.
pub(in crate::terminal) struct RoutePicker {
    routes: Vec<ModelRoute>,
    pub(in crate::terminal) view: SessionView,
    chosen: usize,
}

impl RoutePicker {
    pub(super) fn new(routes: Vec<ModelRoute>) -> Self {
        let rows: Vec<_> = routes.iter().map(|route| AccountRow {
            provider: route.provider, name: route.name.clone(), current: route.current, relogin: route.relogin,
        }).collect();
        let selected = routes.iter().position(|route| route.current).unwrap_or(0);
        Self { view: SessionView { names: aligned_account_rows(&rows), selected }, routes, chosen: selected }
    }

    pub(in crate::terminal) fn chosen(&self) -> &ModelRoute { &self.routes[self.chosen] }
}

impl Tui {
    /// `/model` alone: connection, then its models, then effort. A fixed connection starts at the models.
    pub(super) fn open_model_picker(&mut self) {
        self.pending_connection = None;
        let current = self.conversation.args.model.clone().unwrap_or_else(|| self.conversation.broker_model.clone());
        self.conversation.config.model = current;
        match self.conversation.model_routes() {
            Ok(routes) if routes.is_empty() => {
                let names = self.conversation.model_names(true);
                self.show_models(names);
            }
            Ok(routes) => self.route_view = Some(RoutePicker::new(routes)),
            Err(error) => push(&mut self.log, format!("接続の一覧を取得できませんでした: {}", safe(&error.to_string()))),
        }
    }

    fn show_models(&mut self, mut names: Vec<String>) {
        let selected = names.iter().position(|model| *model == self.conversation.config.model).unwrap_or(0);
        if !self.conversation.config.fixed_native_broker_policy() { names.push(String::new()); }
        self.model_view = Some(SessionView { selected, names });
    }

    pub(super) fn route_event(&mut self, event: Event) {
        let Some(picker) = &mut self.route_view else { return };
        let Event::Key(key) = event else { return };
        if key.kind == KeyEventKind::Release { return; }
        match key.code {
            KeyCode::Esc => self.route_view = None,
            KeyCode::Up => picker.view.selected = picker.view.selected.saturating_sub(1),
            KeyCode::Down => picker.view.selected = (picker.view.selected + 1).min(picker.routes.len() - 1),
            KeyCode::Enter => {
                picker.chosen = picker.view.selected;
                let route = picker.chosen().clone();
                if route.relogin {
                    self.route_view = None;
                    push(&mut self.log, format!("{} は再ログインが必要です。/accounts で認証し直してから選んでください。", safe(&route.label())));
                    return;
                }
                let names = self.conversation.route_models(&route);
                self.show_models(names);
            }
            _ => {}
        }
    }

    pub(super) fn choose_model(&mut self, selection: &str) -> Result<()> {
        for notice in self.conversation.choose_model(selection, &mut self.pending_connection)? {
            push(&mut self.log, notice);
        }
        Ok(())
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
                    if self.model_view.is_none() {self.input=Input::new(format!("/model {model}"));self.model_entry=self.pending_connection.is_some();}
                    self.effort_view=None;
                }
                KeyCode::Enter=>{
                    let selection=format!("{model}:{}",view.names[view.selected]);
                    self.effort_view=None;self.model_view=None;
                    let route=self.route_view.take();
                    // The connection changes only here, together with its model and effort.
                    if let Some(picker)=&route {self.pending_connection=picker.chosen().switch_to.clone();}
                    if let Err(error)=self.choose_model(&selection) {
                        if route.is_some() {self.pending_connection=None;}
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
                KeyCode::Esc => self.model_view=None,
                KeyCode::Up => view.selected = view.selected.saturating_sub(1),
                KeyCode::Down => view.selected = (view.selected + 1).min(view.names.len() - 1),
                KeyCode::Enter => {
                    if view.names[view.selected].is_empty() {
                        self.input=Input::new("/model ".into());
                        self.model_view=None;
                        if let Some(picker)=self.route_view.take() {
                            self.pending_connection=picker.chosen().switch_to.clone();
                            self.model_entry=true;
                            push(&mut self.log,format!("{} で使うモデル名を /model 名前 で入力してください。",safe(&picker.chosen().label())));
                        }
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
