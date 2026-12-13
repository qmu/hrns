use coding_case::run;

#[test]
fn empty_worksheet() {
    assert_eq!(
        run("picking "),
        "id,group,basis,adjustment,available\ntotal,0,0,0,0"
    );
}

#[test]
fn malformed_hidden_row() {
    assert_eq!(run("production group=A|r;B;0;0;0;0"), "ERR");
}

#[test]
fn receiving() {
    assert_eq!(
        run("receiving |row;North;31;27;3;7"),
        "id,group,basis,adjustment,stock\nrow,North,27,10,17\ntotal,1,27,10,17"
    );
}

#[test]
fn invoicing() {
    assert_eq!(
        run("invoicing |row;North;4;11;2;9"),
        "id,group,basis,adjustment,receivable\nrow,North,44,2,51\ntotal,1,44,2,51"
    );
}

#[test]
fn commissions() {
    assert_eq!(
        run("commissions |row;North;111;0;5000;0"),
        "id,group,basis,adjustment,commission\nrow,North,101,5000,51\ntotal,1,101,5000,51"
    );
}

#[test]
fn payroll() {
    assert_eq!(
        run("payroll |row;North;19;3;4;5"),
        "id,group,basis,adjustment,blocks\nrow,North,22,4,3\ntotal,1,22,4,3"
    );
}

#[test]
fn budgeting() {
    assert_eq!(
        run("budgeting |row;North;35;3;2;7"),
        "id,group,basis,adjustment,tranches\nrow,North,35,6,5\ntotal,1,35,6,5"
    );
}

#[test]
fn buffering() {
    assert_eq!(
        run("buffering |row;;22;2;3;5"),
        "id,group,basis,adjustment,cartons\nrow,facility-unassigned,22,9,3\ntotal,1,22,9,3"
    );
}
