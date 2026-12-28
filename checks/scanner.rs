use std::{env, fs, io};

fn main() -> io::Result<()> {
    let args: Vec<_> = env::args_os().collect();
    let source = fs::read_to_string(&args[1])?;
    let arg = |index: u64| u64::from(args[index as usize] == "1");
    let add = |a: u64, b: u64| a.checked_add(b).unwrap();
    let emit = |start: u64, end: u64, event: u64| {
        println!("{start}\n{end}\n{event}");
        Ok::<(), io::Error>(())
    };
    include!(concat!(env!("GILT_ROOT"), "/bootstrap/scan.in"));
    Ok(())
}
