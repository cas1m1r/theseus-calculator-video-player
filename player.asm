; Theseus THV1 player for monochrome TI-84 Plus. pyz80 syntax.
; build.py validates all lengths and appends a fixed, trusted stream at video.
; TI-OS strips the BB 6D signature before entering userMem.
        org 0x9d95
screen: equ 0x9872             ; appBackUpScreen, 768 bytes
        di
        push ix
        push iy
        ld a,1                 ; ignore the ENTER that launched Asm(
        ld (held),a
restart:
        xor a
        out (0x30),a
        out (0x31),a
        ld (paused),a
        ld (waiting),a
        ld hl,(video+8)        ; little-endian record count
        ld (remaining),hl
        ld hl,video+16
; HL walks the stream. DE walks the packed display. No pixel unpacking.
record:
        ld a,(hl)
        ld (mode),a
        inc hl
        ld a,(hl)
        ld (duration),a
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        inc hl
        ld de,screen
        ld a,(mode)
        or a
        jr nz,compressed
        ldir                   ; RAW copies BC bytes and advances both pointers
        jr fullframe
compressed:
        push hl
        add hl,bc
        ld (limit),hl          ; first byte after compressed payload
        pop hl
operation:
        ld a,(hl)
        inc hl
        ld c,a
        and 127
        inc a
        ld b,a                 ; B = output count 1..128
        bit 7,c
        jr nz,repeat
literal:
        ld a,(mode)
        cp 2
        jr z,xorlit
        ld c,b
        ld b,0
        ldir
        jr check
xorlit:
        ld a,(de)              ; old display byte XOR delta byte
        xor (hl)
        ld (de),a
        inc hl
        inc de
        djnz xorlit
        jr check
repeat:
        ld c,(hl)
        inc hl
        ld a,(mode)
        cp 2
        jr z,xorrun
        ld a,c
fill:
        ld (de),a
        inc de
        djnz fill
        jr check
xorrun:
        ld a,c
        or a
        jr nz,flip
        ; A repeated zero delta means the whole region is unchanged.
        ex de,hl
        ld c,b
        ld b,0
        add hl,bc
        ex de,hl
        jr check
flip:
        ld a,(de)
        xor c
        ld (de),a
        inc de
        djnz flip
check:
        ld bc,(limit)
        ld a,h
        cp b
        jr nz,operation
        ld a,l
        cp c
        jr nz,operation
        ld a,(mode)
        cp 2
        jr z,ready             ; inverted old XOR delta stays inverted
fullframe:
        ld a,(invert)
        or a
        jr z,ready
        push hl
        ld hl,screen
        ld bc,768
negative:
        ld a,(hl)
        cpl
        ld (hl),a
        inc hl
        dec bc
        ld a,b
        or c
        jr nz,negative
        pop hl
ready:
        ld (cursor),hl
        ld a,(waiting)
        or a
        jr z,present
; The old frame is still visible on the LCD. The new one waits in RAM.
poll:
        call keys
        ld a,(paused)
        or a
        jr nz,poll
        in a,(4)
        bit 5,a                ; crystal timer 1 has expired
        jr z,poll
        ld hl,(remaining)
        ld a,h
        or l
        jr nz,present
        ld a,(video+7)
        bit 0,a
        jp nz,restart
        jr quit
present:
        ld a,1
        ld (waiting),a
        ld a,0x42              ; 32768 / 328 Hz, about 10 ms per tick
        out (0x30),a
        xor a
        out (0x31),a
        ld a,(duration)
        out (0x32),a
        ld hl,screen
        rst 0x28
        dw 0x5071              ; TI-OS _BufCpy draws all 96 x 64 pixels
        di
        ld hl,(remaining)
        dec hl
        ld (remaining),hl
        ld a,h
        or l
        jr z,poll              ; last frame gets its full display interval
        ld hl,(cursor)
        jp record
; Matrix group FD. Active-low input. One action per press.
keys:
        ld a,255
        out (1),a
        ld a,0xfd
        out (1),a
        ld b,8
settle:
        djnz settle
        in a,(1)
        cpl
        and 0x43
        bit 6,a
        jr nz,leave
        ld c,a
        ld a,(held)
        cpl
        and c
        ld b,a
        ld a,c
        ld (held),a
        bit 1,b
        jr nz,rewind
        bit 0,b
        ret z
        ld a,(paused)
        xor 1
        ld (paused),a
        ret
rewind:
        pop hl                 ; discard keys return address
        jp restart
leave:
        pop hl
quit:
        xor a
        out (0x30),a
        out (0x31),a
        dec a
        out (1),a
        pop iy
        pop ix
        ei
        ret
remaining: dw 0
cursor: dw 0
limit: dw 0
mode: db 0
duration: db 0
held: db 0
paused: db 0
waiting: db 0
invert: db 0
video:
