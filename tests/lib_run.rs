//! Unit tests for the library's public `hrns::run` line evaluator.

use hrns::run;

#[test]
fn empty_input_yields_empty_output() {
    assert_eq!(run(""), "");
}

#[test]
fn evaluates_precedence_parentheses_and_integer_division() {
    assert_eq!(run("1 + 2 * 3"), "7");
    assert_eq!(run("(1 + 2) * 3"), "9");
    assert_eq!(run("7 % 3"), "1");
    assert_eq!(run("-7 / 2"), "-3");
}

#[test]
fn power_is_right_associative_and_binds_tighter_than_unary_minus() {
    assert_eq!(run("2 ^ 3 ^ 2"), "512");
    assert_eq!(run("-2 ^ 2"), "-4");
    assert_eq!(run("(-1) ^ 65"), "-1");
    assert_eq!(run("2 ^ -1"), "ERR");
}

#[test]
fn assignments_persist_across_lines_and_one_trailing_newline_is_ignored() {
    assert_eq!(run("x = 4\nx * x\n"), "4\n16");
    assert_eq!(run("1\n\n"), "1\nERR");
}

#[test]
fn invalid_lines_report_err_without_stopping_later_lines() {
    assert_eq!(run("1 / 0\n2"), "ERR\n2");
    assert_eq!(run("007"), "ERR");
    assert_eq!(run("y"), "ERR");
    assert_eq!(run("a = b = 1"), "ERR");
    assert_eq!(run("X"), "ERR");
    assert_eq!(run("1 +"), "ERR");
    assert_eq!(run("(1"), "ERR");
}

#[test]
fn failed_assignment_does_not_bind_and_overflow_is_err() {
    assert_eq!(run("x = 1 / 0\nx"), "ERR\nERR");
    assert_eq!(run("9223372036854775807 + 1"), "ERR");
    assert_eq!(run("2 ^ 64"), "ERR");
    assert_eq!(run("2 ^ 62"), "4611686018427387904");
}
