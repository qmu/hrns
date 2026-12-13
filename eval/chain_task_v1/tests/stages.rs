fn decode(hex: &str) -> String {
    let bytes = hex
        .as_bytes()
        .chunks_exact(2)
        .map(|pair| u8::from_str_radix(std::str::from_utf8(pair).unwrap(), 16).unwrap())
        .collect();
    String::from_utf8(bytes).unwrap()
}

#[test]
fn stage() {
    let Ok(cases) = std::env::var("STEP_CHAIN_CASES") else {
        assert_eq!(step_chain::run("PUSH 12\nPUSH -4"), "STACK [12, -4]\n");
        return;
    };
    assert!(!cases.is_empty(), "missing stage fixtures");
    let count = cases.lines().count();
    for (index, case) in cases.lines().enumerate() {
        let mut fields = case.split(' ');
        let input = fields.next().unwrap();
        let expected = fields.next().unwrap();
        let (input, expected) = (decode(input), decode(expected));
        let observed = step_chain::run(&input);
        if observed != expected {
            // Earlier stages can use their original error format or the later one.
            let alternate = fields.next().map(decode).unwrap_or(expected);
            assert_eq!(observed, alternate, "input: {input:?}");
        }
        if index < 10 {
            println!("{:02} input {input:?} => {observed:?}", index + 1);
        }
    }
    println!("Verified {count} cases.");
}
