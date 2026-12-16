//! No key text is copied. Motion is relative to the last tagged cursor position.
#[derive(Default)]
pub(super) struct Takeover {
    origin: Option<[f64; 2]>,
    physical: [f64; 2],
}

impl Takeover {
    pub fn event(&mut self, nonce: i64, tag: i64, motion: Option<([f64; 2], [i64; 2])>) -> bool {
        if tag == nonce {
            if let Some((point, _)) = motion {
                self.origin = Some(point);
            }
            return false;
        }
        let Some(([x, y], [dx, dy])) = motion else {
            return true;
        };
        let [ox, oy] = *self.origin.get_or_insert([x - dx as f64, y - dy as f64]);
        // Tagged glide positions can interleave with smaller untagged deltas.
        self.physical[0] += dx as f64;
        self.physical[1] += dy as f64;
        (x - ox).hypot(y - oy) > 12.
            || self.physical[0].hypot(self.physical[1]) > 12.
            || (dx as f64).hypot(dy as f64) > 12.
    }
}
