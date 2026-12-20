import numpy as np
import struct
import sys
import os

# Property	Specification
# Processor	Z80
# Display resolution	96 × 64
# Color depth	1 bit per pixel
# Framebuffer size	768 bytes
# Bytes per row	12
# Byte order	Little-endian
# Target playback	10 FPS
# Stretch goal	15 FPS
# Initial compressed video budget	6 KB
# Target decoder working memory	Under 1 KB beyond framebuffer

def parse_global_header(header_bytes):
    """
    Parses the global header of the video file and returns a dictionary with the header fields.
    
    Parameters:
        header_bytes (bytes): The bytes representing the global header.
    
    Returns:
        dict: A dictionary containing the parsed header fields.
    
        GLOBAL HEADER FORMAT (16 bytes):

        | Offset | Size | Type | Field | Expected value |
        |---|---:|---|---|---|
        | `0x00` | 4 | ASCII | Magic | `THV1` |
        | `0x04` | 1 | uint8 | Width | 96 |
        | `0x05` | 1 | uint8 | Height | 64 |
        | `0x06` | 1 | uint8 | Bits per pixel | 1 |
        | `0x07` | 1 | uint8 | Flags | 0 = normal, 1 = loop |
        | `0x08` | 2 | uint16 | Frame count | Variable |
        | `0x0A` | 2 | uint16 | Timebase (ms) | 10 |
        | `0x0C` | 2 | uint16 | Total frame-record bytes | Variable |
        | `0x0E` | 2 | uint16 | Reserved | 0 |
    """
    if len(header_bytes) != 16:
        raise ValueError("Global header must be exactly 16 bytes long.")

    magic, width, height, bpp, flags, frame_count, timebase, total_frame_bytes, reserved = struct.unpack("<4sBBBBHHHH", header_bytes)
    
    if magic != b'THV1':
        raise ValueError("Invalid magic number in global header.")
    
    return {
        "magic": magic.decode(),
        "width": width,
        "height": height,
        "bits_per_pixel": bpp,
        "flags": flags,
        "frame_count": frame_count,
        "timebase_ms": timebase,
        "total_frame_bytes": total_frame_bytes,
        "reserved": reserved
    }


def parse_frame_header(frame_header_bytes):
    """
    Parses the frame header and returns a dictionary with the header fields.
    
    Parameters:
        frame_header_bytes (bytes): The bytes representing the frame header.

    | ID | Method | Status |
    |---|---|---|
    | `0x00` | RAW | Implemented |
    | `0x01` | RLE | Implemented |
    | `0x02` | XOR + RLE | Planned |
    """
    if len(frame_header_bytes) != 4:
        raise ValueError("Frame header must be exactly 4 bytes long.")

    encoding_id, duration_ticks, payload_length = struct.unpack("<BBH", frame_header_bytes)
    
    return {
        "encoding_id": encoding_id,
        "duration_ticks": duration_ticks,
        "payload_length": payload_length
    }


def decode_frame_raw(raw_data: bytes, global_header:dict, frame_header:dict):
    """
    """
    width = global_header['width']
    height = global_header['height']
    img_data = []

    for i in range(height):
        row_data = raw_data[i*12:12*i+12]
        row = []
        for element in row_data:
            bits = list(format(element, '08b'))
            row += [int(e) for e in bits]
        img_data.append(row)

    return img_data


def decode_frame_rle(raw_data: bytes, global_header:dict, frame_header:dict):
    """
    Decodes a frame using Run-Length Encoding (RLE).
    
    Parameters:
        raw_data (bytes): The raw bytes of the frame data.
        global_header (dict): The parsed global header information.
        frame_header (dict): The parsed frame header information.
    
    Returns:
        list: A 2D list representing the decoded image data.
    """
    width = global_header['width']
    height = global_header['height']
    total_bytes = frame_header['payload_length']
    img_data = []
    i = 0
    while i < total_bytes:
        byte = raw_data[i]
        bits =  format(byte, '08b')
        ctl_bit = bits[0]
        if ctl_bit == '1':
            n_repeats = int(''.join(bits[1:]),2) + 1
            literal = raw_data[i+1]
            next_data = [literal for j in range(n_repeats)]
            i += 2
        else:

            n_repeats = int(''.join(bits[1:]),2) + 1
            literal = raw_data[i+1:i+1+n_repeats]
            next_data = literal
            i += len(next_data) + 1
        img_data.extend(next_data)
   
    assert len(img_data) == 768 # Make sure we have exactly 768 bytes for the framebuffer
    decompressed = decode_frame_raw(bytes(img_data), global_header=global_header, frame_header=frame_header)
    return decompressed


def decode_frame_xor(prior_frame:bytes, prior_header:dict, current_frame:bytes, global_header:dict, frame_header:dict):
    """
    
    """
    width = global_header['width']
    height = global_header['height']
    total_bytes = frame_header['payload_length']

    # undo the RLE first to get XOR'd data 
    delta_bytes = decode_frame_rle(current_frame,global_header,frame_header)
    # undo XOR with prior frame
    frame = np.bitwise_xor(prior_frame,delta_bytes)
    return frame

def main():
    if len(sys.argv) < 2:
        file_input = 'rickspin_xor+rle.thv' # for debugging
    else:
        file_input = sys.argv[1]
    # 1. Read and parse the 16-byte global header.
    try:
        with open(file_input, "rb") as f:
            global_header = parse_global_header(f.read(16))
        f.close()
    except FileNotFoundError:
        raise f'[X] Unable to find input_file {file_input}'
    
    n_frames = global_header['frame_count']
    last_frame = []
    last_header = {}
    with open(file_input, "rb") as f:
        f.seek(16)
        # 2. Iterate frame_count times.
        for n in range(n_frames):
            # 3. For each frame:
            # - Read its 4-byte header.
            frame_header = parse_frame_header(f.read(4))
            # - Read exactly payload_length bytes.
            raw_frame_data = f.read(frame_header['payload_length'])
            # - Determine the decoding method from encoding_id.
            encoding = frame_header['encoding_id']
            # - Decompress if necessary.
            if frame_header['encoding_id'] == 0:
                # RAW
                decoded_frame = decode_frame_raw(raw_frame_data, global_header=global_header, frame_header=frame_header)
            elif frame_header['encoding_id'] == 1:
                # RLE
                decoded_frame = decode_frame_rle(raw_frame_data, global_header=global_header, frame_header=frame_header)
            elif frame_header['encoding_id'] == 2:
                # XOR + RLE
                if n==0:
                    decoded_frame = decode_frame_raw(raw_frame_data, global_header=global_header, frame_header=frame_header)
                else:
                    decoded_frame = decode_frame_xor(last_frame, last_header, raw_frame_data,global_header,frame_header)
            
            last_frame = decoded_frame
            last_header = frame_header
            # - Verify the resulting framebuffer contains exactly 768 bytes.
            # - Unpack the bits into a (64, 96) NumPy array.
            # - Append the reconstructed image to your frame list.
    f.close()
    
    # 4. Verify you've consumed exactly total_frame_bytes after the global header.
    

    print(global_header)
    print(frame_header)



if __name__ == "__main__":
    main()