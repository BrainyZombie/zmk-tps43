/* Installed S140 6.1.1 reserves 0x0000..0x25fff, including the MBR.
 * Cap this test to 128 KiB. No radio stack is enabled at runtime. */
MEMORY {
    FLASH : ORIGIN = 0x26000, LENGTH = 128K
    RAM : ORIGIN = 0x20000008, LENGTH = 256K - 8
}
