#![no_std]
use touch::{Contact, Frame};

pub const WIDTH: f32 = 150.0;
pub const HEIGHT: f32 = 90.0;
pub const STEP_MS: u64 = 8;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Trace {
    Scroll,
    Reverse,
    Spread,
    Pinch,
    Left,
    Right,
    Peek,
}

impl Trace {
    pub fn parse(packet: &[u8]) -> Option<Self> {
        Some(match packet {
            b"pad scroll\n" => Self::Scroll,
            b"pad reverse\n" => Self::Reverse,
            b"pad spread\n" => Self::Spread,
            b"pad pinch\n" => Self::Pinch,
            b"pad left\n" => Self::Left,
            b"pad right\n" => Self::Right,
            b"pad peek\n" => Self::Peek,
            _ => return None,
        })
    }
    pub fn steps(self) -> u32 {
        match self {
            Self::Peek => 180,
            Self::Left | Self::Right => 68,
            _ => 108,
        }
    }
    // Place the fingers together, then ease in and out. Peek reverses
    // partway through a swipe so an interactive Spaces transition is visible.
    pub fn frame(self, index: u32) -> Frame {
        let mut f = Frame::default();
        if index >= self.steps() {
            return f;
        }
        let mut contact = |x_mm, y_mm| {
            let id = 1 + f.contacts.len() as u8;
            f.contacts
                .push(Contact {
                    id,
                    x_mm,
                    y_mm,
                    confident: true,
                    ..Default::default()
                })
                .unwrap();
        };
        let t = index.saturating_sub(5) as f32 / (self.steps() - 6) as f32;
        let ease = |u: f32| u * u * (3.0 - 2.0 * u);
        let p = ease(t);
        match self {
            Self::Scroll | Self::Reverse => {
                let y = if self == Self::Scroll {
                    68. - 46. * p
                } else {
                    22. + 46. * p
                };
                contact(65., y);
                contact(85., y);
            }
            Self::Spread | Self::Pinch => {
                let r = if self == Self::Spread {
                    12. + 34. * p
                } else {
                    46. - 34. * p
                };
                contact(75. - r, 45. + r * 0.3);
                contact(75. + r, 45. - r * 0.3);
            }
            Self::Left | Self::Right | Self::Peek => {
                let x = match self {
                    Self::Left => 115. - 80. * p,
                    Self::Right => 35. + 80. * p,
                    _ => 90. - 24. * ease(((1. - (2. * t - 1.).abs()) * 1.25).min(1.0)),
                };
                contact(x - 16., 48.);
                contact(x, 43.);
                contact(x + 16., 46.);
            }
        }
        f
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use personality_magic_trackpad::Encoder;
    #[test]
    fn rejects_partial_unknown_and_multiple_triggers() {
        for packet in [
            b"pad left".as_slice(),
            b"left\n",
            b"pad right\npad left\n",
            b"",
            b"pad status\n",
        ] {
            assert_eq!(Trace::parse(packet), None);
        }
    }
    #[test]
    fn verify_usb_reports() {
        for (command, n) in [
            (b"pad scroll\n".as_slice(), 2),
            (b"pad reverse\n", 2),
            (b"pad spread\n", 2),
            (b"pad pinch\n", 2),
            (b"pad left\n", 3),
            (b"pad right\n", 3),
            (b"pad peek\n", 3),
        ] {
            let trace = Trace::parse(command).unwrap();
            let mut encoder = Encoder::new(WIDTH, HEIGHT);
            for i in 0..=trace.steps() {
                let f = trace.frame(i);
                let reports = encoder.encode(&f, i * STEP_MS as u32);
                let lift = i == trace.steps();
                assert_eq!(reports.len(), if lift { 4 } else { 1 });
                let r = &reports[0];
                assert_eq!(&r[..2], &[2, 0]);
                assert_eq!(r.len(), 12 + 9 * n);
                let mut ids = 0u16;
                for c in r[12..].chunks_exact(9) {
                    assert_eq!(
                        c[3] >> 5,
                        if lift {
                            7
                        } else if i == 0 {
                            3
                        } else {
                            4
                        }
                    );
                    ids |= 1 << (c[8] & 15);
                }
                // Lift records may be reordered by swap_remove.
                assert_eq!(ids, (2 << n) - 2);
                if lift {
                    assert_eq!(reports.last().unwrap().len(), 12);
                }
            }
        }
    }
    #[test]
    fn peek_reverses_and_pinch_changes_distance() {
        use Trace::*;
        let x = |g: Trace, i| g.frame(i).contacts[0].x_mm;
        assert!(x(Peek, 90) < x(Peek, 0));
        assert_eq!(x(Peek, 0), x(Peek, 179));
        assert!(x(Pinch, 0) < x(Pinch, 107));
        assert!(x(Spread, 0) > x(Spread, 107));
    }
}
