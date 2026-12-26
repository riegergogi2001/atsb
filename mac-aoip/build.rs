// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
//! Builds the half of the driver's connection that belongs into the service (driver/service_side.c): XPC has no interface but that of C.
fn main() {
    println!("cargo:rerun-if-changed=driver/service_side.c");
    println!("cargo:rerun-if-changed=driver/service_side.h");
    println!("cargo:rerun-if-changed=driver/shared.h");
    cc::Build::new().file("driver/service_side.c").flag("-fblocks").std("c11").compile("service_side");
}
