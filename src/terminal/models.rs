//! Terminal model and effort picker rendering.
use super::*;

impl Tui {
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
                    if self.model_view.is_none() {self.input=Input::new(format!("/model {model}"));}
                    self.effort_view=None;
                }
                KeyCode::Enter=>{
                    let selection=format!("{model}:{}",view.names[view.selected]);
                    self.effort_view=None;
                    match self.choose_model(&selection) {
                        Ok(())=>self.model_view=None,
                        Err(error)=>{self.model_view=None;push(&mut self.log,error.to_string());}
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
