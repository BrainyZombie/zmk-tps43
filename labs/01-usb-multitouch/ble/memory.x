/* Installed S140 6.1.1 reserves 0x0000..0x25fff, including the MBR.
 * Cap this test to 384 KiB. Radio uses the linked SDC, not S140. */
MEMORY {
    FLASH : ORIGIN = 0x26000, LENGTH = 384K
    RAM : ORIGIN = 0x20000008, LENGTH = 224K - 8
}
