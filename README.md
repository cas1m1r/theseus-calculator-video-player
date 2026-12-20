# Theseus • TI-84 Calculator Video Player

A native THV1 player for the monochrome TI-84 Plus. The included THVPLAY.8xp embeds the ten frames in demo.thv (your Rickspin XOR file). The build sets loop bit 0 in the embedded copy. Your original file stays unchanged. At the requested 10 fps this clip repeats every second. The jump at the seam comes from extracting only ten of the GIF's fifteen frames.

## Encoding content
To encode the content you want to play on the calculator use the following syntax: 
```
python encoder.py samples\rickspin.gif
```
A sample GIF is included but you can use your own. Not all GIFs will fit, the TI-84 has limited RAM so try and pick somewhat small files. 


## First run

1. Back up calculator data first. Native assembly can reset RAM if it crashes. Keep a copy of any existing THVPLAY program before transferring.
2. Send just THVPLAY.8xp to RAM via WebTiLP or your usual transfer tool. Leave roughly 16 KiB free before transfer to accommodate the stored program and execution copy.
3. On the home screen press 2nd then 0 (CATALOG). Select Asm( and press ENTER. Press PRGM, select THVPLAY under EXEC and press ENTER. Close the parenthesis and press ENTER again. The command should read `Asm(prgmTHVPLAY)`.
4. Release ENTER after launch. Tap ENTER to pause or resume, + to restart and play, CLEAR to exit. Exit before leaving the calculator unattended. The player polls continuously with normal interrupts disabled.

No shell or OS change required. Built specifically for the monochrome 84 Plus. Do not run on a plain 83 Plus, CE or CSE.

## Build your own clip

Use Python 3.11 or newer in a virtual environment. From this directory run

```sh
python -m pip install pyz80==1.3.0
python build.py demo.thv --loop
python build.py myvideo.thv --name MOVIE
```

Each build writes NAME.8xp in the current directory, replacing any existing output of that name. Use --loop to force continuous playback. Otherwise the file flag decides. Input defaults to your current bright=1 convention. For black=1 input add --one-black. Build.py accepts up to 8,475 THV bytes with this stub and a conservative 8,811-byte program body cap. It measures the assembled code each time. Larger clips need shorter cuts or another storage design.

## Read the assembly alongside Python

Start at record in player.asm. HL is your input index plus the base address. DE points to the next output byte in appBackUpScreen (0x9872 through 0x9B71). B counts output bytes for a run. C holds a control byte or repeat value. BC together holds 16-bit lengths for LDIR. A does comparisons and XOR. IX and IY are preserved on the stack. The stub starts at 0x9D95 and uses its last 12 bytes for state including the polarity switch. No second 768-byte RAM buffer is allocated.

1. **restart** reads the frame count from header offset 8. HL skips the 16-byte global header. The builder checks geometry, timebase, lengths and supported modes before assembly packaging. The CPU trusts the embedded data. Never patch unchecked bytes into the executable.
2. **record** reads mode, duration and little-endian payload size. RAW uses LDIR to copy BC bytes. For compressed frames, limit stores the address just beyond this payload. The next record starts exactly there.
3. **operation** computes (control AND 127) + 1. Bit 7 chooses repeat or literal. A literal copies B incoming bytes. A repeat takes one incoming byte and fills B destinations. Runs can cross LCD rows.
4. **xorlit / xorrun** apply deltas directly to the old packed frame. A zero repeat just advances DE. Python unpacks bits for plotting. Here each byte already represents eight adjacent LCD pixels.
5. **fullframe** optionally complements independent frames. The identity (~previous) XOR delta = ~(previous XOR delta) means delta frames need no separate inversion.
6. **present** arms crystal timer 1 and calls TI-OS _BufCpy through RST 28h and selector 5071h. The LCD retains this picture while the next frame is reconstructed in RAM. **poll** waits for expiry before presenting again. The timer ticks at 32768/328 Hz. A ten-tick interval is approximately 100.1 ms. If decoding takes longer, the player shows the frame late. No frames are skipped. Pausing holds the current LCD image and resuming after expiry presents the pending frame.
7. **keys** reads active-low port 1 group FD. The held mask detects new presses. **quit** stops the timer, resets the keypad selection, restores registers and returns to TI-OS.

Hardware references [crystal timer](https://wikiti.brandonw.net/index.php?title=83Plus:Ports:30) and [keyboard matrix](https://learn.cemetech.net/index.php/Z80:Ports:Port01).

## Repeat the checks

```sh
python -m pip install z80==1.2.0 tivars==1.1.1
python verify.py
```

Optionally pass paths to matching RAW and RLE files after verify.py. The script compares each against demo.thv. It checks the packaged program and executes the actual Z80 instructions, intercepting the ROM call to inspect all 768 bytes. It models key inputs and timer expiry. It also tests long runs, loop rollover, restart, pause, resume and clean exit. This does not simulate ROM internals, real key bounce, timer accuracy or LCD behavior. Physical hardware testing remains outstanding.
