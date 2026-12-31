#[path="../../../../01-usb-multitouch/src/lib.rs"]
mod traces;
use traces::Trace::*;
use personality_magic_trackpad::{Encoder, Features, Surface};
use std::io::{self, Write};
fn main() {
    let mut stream = io::stdout().lock();
    for t in [Scroll,Reverse,Spread,Pinch,Left,Right,Peek,Scroll] {
        let mut encoder=Encoder::new(traces::WIDTH,traces::HEIGHT);
        for i in 0..=t.steps() {
            for r in encoder.encode(&t.frame(i), i*traces::STEP_MS as u32) {
                assert_eq!(r[0],2);
                stream.write_all(&r[1..]).unwrap();
            }
        }
    }
    let f=Features::new(Surface {width:15000, height:9000});
    let mut buf=[0;80];
    for id in [0,2,0xdb,0xd1,0xd3,0xd0,0xa1,0xd9,0x7f,0xc8] {
        let n=f.get(id,&mut buf).unwrap();
        stream.write_all(&buf[1..n]).unwrap();
    }
}
