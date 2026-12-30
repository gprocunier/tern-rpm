// SPDX-License-Identifier: MIT
// Independent extension methods for sqzer-rav1d's typed conversions.
// Only the public call sites are needed. Delegate semantics to Rust's traits.
#![no_std]

pub trait To: Sized {
    #[inline]
    fn to<D>(self) -> D where Self: Into<D> {
        self.into()
    }

    #[inline]
    fn try_to<D>(self) -> Result<D, <Self as TryInto<D>>::Error> where Self: TryInto<D> {
        self.try_into()
    }
}

impl<S> To for S {}

#[test]
fn checked_and_infallible_conversions() {
    assert_eq!(u8::MAX.to::<u16>(), 255);
    assert_eq!(255_u16.try_to::<u8>(), Ok(255));
    assert!(256_u16.try_to::<u8>().is_err());
}
