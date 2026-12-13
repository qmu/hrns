pub fn run(input: &str) -> String {
    let bytes=input.as_bytes();let mut pos=0;let mut fields:Vec<Vec<u8>>=Vec::new();
    loop {
        let mut value=Vec::new();
        if bytes.get(pos)==Some(&b'"') {
            pos+=1;
            loop {
                match bytes.get(pos) {
                    None=>return "ERR".into(),
                    Some(b'"')=>{
                        pos+=1;
                        if bytes.get(pos)==Some(&b'"') {value.push(b'"');pos+=1;}
                        else {break;}
                    },
                    Some(&v)=>{value.push(v);pos+=1;}
                }
            }
        } else {
            while let Some(&v)=bytes.get(pos) {
                if v==b',' || v==b'\r' || v==b'\n' {break;}
                if v==b'"' {return "ERR".into();}
                value.push(v);pos+=1;
            }
        }
        fields.push(value);
        match bytes.get(pos) {
            None=>break,
            Some(b',')=>{pos+=1;},
            Some(b'\n') if pos+1==bytes.len()=>break,
            Some(b'\r') if pos+2==bytes.len() && bytes[pos+1]==b'\n'=>break,
            _=>return "ERR".into()
        }
    }
    fields.iter().map(|value| {
        let hex:String=value.iter().map(|b|format!("{b:02x}")).collect();
        format!("{}:{}",value.len(),hex)
    }).collect::<Vec<_>>().join(";")
}
