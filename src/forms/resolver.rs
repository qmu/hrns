use super::{
    Catalogue, MeasuredBudgets, Plugin, Profile, ResolutionError, ResolutionInput, SessionPlan,
};
use std::result::Result;

#[allow(dead_code)]
pub fn resolve(
    _input: &ResolutionInput,
    _registry: &[Plugin],
    _profiles: &[Profile],
) -> Result<(SessionPlan, Catalogue), ResolutionError> {
    Err(ResolutionError::Unimplemented)
}

#[allow(dead_code)]
pub fn verify_budgets(
    _plan: &SessionPlan,
    _measured: &MeasuredBudgets,
) -> Result<(), ResolutionError> {
    Err(ResolutionError::Unimplemented)
}
