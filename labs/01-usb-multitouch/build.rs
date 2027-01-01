fn main() {
    if std::env::var("TARGET").unwrap() == "thumbv7em-none-eabihf" {
        println!("cargo:rerun-if-changed=memory.x");
        println!("cargo:rustc-link-search={}", env!("CARGO_MANIFEST_DIR"));
        println!("cargo:rustc-link-arg-bins=--nmagic");
        println!("cargo:rustc-link-arg-bins=-Tlink.x");
    }
}
