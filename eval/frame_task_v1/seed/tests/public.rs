use frame_repair::run;
#[test] fn empty_stream() { assert_eq!(run(""), ""); }
#[test] fn one_frame() { assert_eq!(run("000161"), "61"); }
#[test] fn split_header() { assert_eq!(run("00|01|61"), "61"); }
#[test] fn incomplete_tail() { assert_eq!(run("000261"), "ERR"); }
