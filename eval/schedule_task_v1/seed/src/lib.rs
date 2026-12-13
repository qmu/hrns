#[derive(Clone, Debug)]
pub struct Job {
    pub id: String,
    pub cost: u32,
    pub deps: Vec<String>,
}

pub fn schedule(_jobs: &[Job], _capacity: u32) -> Result<Vec<Vec<String>>, String> {
    unimplemented!("implement the public scheduling contract")
}
