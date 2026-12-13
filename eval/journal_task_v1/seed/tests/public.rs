use journal_repair::run;
#[test] fn committed_value() {assert_eq!(run("BEGIN a\nPUT x 7\nCOMMIT a\nGET x"),"x=7");}
#[test] fn aborted_value() {assert_eq!(run("BEGIN a\nPUT x 7\nABORT a\nDUMP"),"-");}
#[test] fn sorted_values() {assert_eq!(run("BEGIN a\nPUT z 2\nPUT a -1\nCOMMIT a\nDUMP"),"a=-1,z=2");}
#[test] fn replay_addition() {assert_eq!(run("BEGIN a\nPUT x 1\nCOMMIT a\nBEGIN b\nADD x 2\nCOMMIT b\nBEGIN b\nADD x 2\nCOMMIT b\nGET x"),"x=3");}
