from PIL import Image, ImageOps, ImageEnhance
import numpy as np
import struct
import PIL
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

def decompose_gif(gif_path):
    """
    Decomposes a GIF file into its individual frames and returns them as a list of numpy arrays.
    
    Parameters:
        gif_path (str): The path to the GIF file.
    
    Returns:
        list: A list of numpy arrays, each representing a frame of the GIF.
    """
    if os.path.isdir('frames'):
        print(f'[+] Cleaning old frames')
        # Remove all PNG files in the directory
        if os.name == 'nt':
            # should sanitize the path to avoid command injection
            os.system(f'del /s /q frames')
            os.system('rmdir frames')
        elif os.name == 'posix':
            os.system(f'rm -f frames/*.png')
    os.mkdir('frames')

    os.system(f'ffmpeg -i {gif_path} -fps_mode passthrough -frames:v 10 frames\\%04d.jpg')

    frames = []
    for frame_file in sorted(os.listdir('frames')):
        if frame_file.endswith('.jpg'):
            frame_path = os.path.join('frames', frame_file)
            with PIL.Image.open(frame_path) as img:
                gray = ImageOps.exif_transpose(img).convert("L")
                # Convert the image to grayscale and then to a numpy array
                # Resize the frame to 96x64 
                gray = ImageOps.fit(gray, (96, 64), method=PIL.Image.Resampling.LANCZOS)
                # gray = ImageEnhance.Contrast(gray).enhance(1.0)
                # make a biary image by thresholding
                g = np.array(gray)
                binary = np.zeros(g.shape, dtype=np.uint8)
                binary[np.where(g > 67)] = 1
                binary[np.where(g <= 67)] = 0
                frames.append(binary)
    return frames


def xor_encode_packet(first_frame: bytes, next_frame: bytes):
    """
    XOR encodes the given packed bytes using a simple XOR operation with the previous byte.
    
    Parameters:
        first_frame (np.array): The first frame's image array.
        next_frame (np.array): The next frame's image array.
    
    Returns:
        bytes: The XOR encoded bytes packed after run length encoding.

    Encoding pipeline
    1. Start with binary image arrays (64, 96).
    2. Run encode_frame() to bit-pack each image into (64, 12).
    3. XOR the current packed frame with the previous packed frame.
    4. Run rle_encode_packet() on the resulting delta bytes.
    5. Run pack_frame() with encoding ID 2 to attach the frame header.
    6. Save the current packed frame as the previous frame for the next iteration.
    """
    # step 1-2
    encoded_a =  np.array(encode_frame(first_frame), dtype=np.uint8)
    encoded_b =  np.array(encode_frame(next_frame), dtype=np.uint8)
    # step 3
    delta = np.bitwise_xor(encoded_a, encoded_b)
    # step 4
    rle_frame = rle_encode_packet(delta.tobytes())
    # step 5 and 6 will happen in main
    # result = pack_frame(rle_frame, 2, 10)
    return rle_frame



def rle_encode_packet(packed: bytes):
    """
    """
    if not packed:
        return b''

    encoded = b''
    prev_val = packed[0]
    n_counts = 1

    running_set = []

    for val in packed[1:]:
        if val == prev_val and n_counts < 128:
            n_counts += 1
        else:
            if n_counts == 1:
                running_set.append(prev_val)

                if len(running_set) == 128:
                    encoded += create_literal(running_set)
                    running_set = []
            else:
                if running_set:
                    encoded += create_literal(running_set)
                    running_set = []

                encoded += create_encoded_value((n_counts, prev_val))
                

            prev_val = val
            n_counts = 1

    # Flush remaining run
    if n_counts == 1:
        running_set.append(prev_val)
        encoded += create_literal(running_set)
    else:
        if running_set:
            encoded += create_literal(running_set)

        encoded += create_encoded_value((n_counts, prev_val))

    return encoded

def create_literal(values: list):
    assert 1 <= len(values) <= 128

    control = len(values) - 1

    return struct.pack("<B", control) + bytes(values)

def create_encoded_value(rle_tuple: tuple):
    """
    Creates an encoded value based on the RLE tuple.
    
    Parameters:
        rle_tuple (tuple): A tuple containing the count and value to be encoded.
    
    Returns:
        int: The encoded value.
    """
    count, value = rle_tuple
    encoding = b''
    if count > 1:
        # REPEAT operation
        bstring = '1' + format(count - 1, '07b').replace(' ','1')  # 7 bits for count minus one
        encoding = struct.pack('<B', int(bstring, 2)) + struct.pack('B', value)
    else:
        # LITERAL operation
        bstring = '0' + format(count - 1, '07b').replace(' ','0')  # 7 bits for count minus one
        encoding = struct.pack('<B', int(bstring, 2)) + struct.pack('B', value)
    return encoding


def encode_frame(frame: np.array):
    result = []
    for row in frame:
        # Convert each row into a 12-byte value based on their binary representation
        inner = []
        for j in range(12):
            byte_value = 0
            for i in range(8):
                byte_value <<= 1
                byte_value |= int(row[j*8 + i])
            inner.append(byte_value)
        result.append(inner)
    return result

def build_header(frames: list, encoded_data_size: int):
    """
    Builds the header for the THV1 file format.
    
    Parameters:
        frames (list): A list of numpy arrays representing the frames.
    """
    magic = b'THV1'
    packet = struct.pack('<4s',magic)
    n_frames = len(frames)
        
    packet += struct.pack("<B", 96)  # Width
    packet += struct.pack("<B", 64)  # Height   
    packet += struct.pack("<B", 1)   # Bits per pixel
    packet += struct.pack("<B", 0)   # Flags
    packet += struct.pack("<H", n_frames)   # Frame count
    packet += struct.pack("<H", 10)  # Timebase in milliseconds
    # total_frame_record_bytes = n_frames * (4 + 768)
    packet += struct.pack("<H", encoded_data_size)  # Total frame-record bytes
    packet += struct.pack("<H", 0)   # Reserved
    return packet

def pack_frame(frame: bytes, encoding_id: int = 0, duration_ticks: int = 10):
    """
    | Offset | Size | Field |
    |---|---:       |-------------------------------|
    | 0 | 1 byte    | Encoding ID                   |
    | 1 | 1 byte    | Duration in 10 ms ticks       |
    | 2 | 2 bytes   | Payload length, little-endian |
    | 4 | Variable  | Encoded framebuffer data      |
    --------------------------------------------------
    | Offset | Size | Type | Field |
    |---|---:|---|---|
    | `0x00` | 4 | ASCII | Magic `THV1` |
    | `0x04` | 1 | uint8 | Width = 96 |
    | `0x05` | 1 | uint8 | Height = 64 |
    | `0x06` | 1 | uint8 | Bits per pixel = 1 |
    | `0x07` | 1 | uint8 | Flags |
    | `0x08` | 2 | uint16 | Frame count |
    | `0x0A` | 2 | uint16 | Timebase in milliseconds = 10 |
    | `0x0C` | 2 | uint16 | Total frame-record bytes |
    | `0x0E` | 2 | uint16 | Reserved = 0 |
    | ID | Method |
    |---|---|
    | `0x00` | RAW |
    | `0x01` | RLE |
    | `0x02` | XOR + RLE |
    """
    packet = b''
    # per frame header
    packet += struct.pack("<B", encoding_id)  # Encoding ID
    packet += struct.pack("<B", duration_ticks)  # Duration in 10 ms ticks
    size = len(frame)
    packet += struct.pack("<H", size)  # Payload length, little-endian
    for val in frame:
        packet += struct.pack("<B", val)
    return packet

def main():
    # TODO: check args and show a help screen if missing essential arguments
    file_in = sys.argv[1]

    # TODO: parse encoding types


    encoding_format = "xor+rle" #"raw" or "rle" or "xor+rle"

    formats = {"raw": 0, "rle": 1, "xor+rle": 2}
    encoding_id = formats[encoding_format]
    # packers  = {0: pack_frame, 1: rle_encode_packet}
    frames = decompose_gif(file_in)
    # now convert each row into a 12byte value based on their binary representation
    
    encoded_data = b''
    index = 0
    for frame in frames:
        
        assert frame.shape == (64, 96)
        encoded = np.array(encode_frame(frame), dtype=np.uint8)
        assert encoded.shape == (64, 12)
        assert encoded.nbytes == 768
        assert np.array_equal(
            encoded,
            np.packbits(frame, axis=1, bitorder="big")
        )
        #
        if encoding_id == 0:
            payload = encoded.tobytes()
        elif encoding_id == 1:
            payload = rle_encode_packet(encoded.tobytes())
        elif encoding_id == 2:
            if index == 0:
                payload = encoded.tobytes()
            else:
                payload = xor_encode_packet(frames[index-1], frame)
        else:
            raise NotImplementedError
        if encoding_id !=2 or (encoding_id == 2 and index>0):
            data = pack_frame(payload, encoding_id, 10)
        else:
            data = pack_frame(payload, 0, 10)
        # track total bytes for header
        encoded_data += data
        index += 1

    final_payload = build_header(frames, len(encoded_data)) + encoded_data
    raw_size = 16 + len(frames) * 772
    actual_size = len(final_payload)

    print(f"Encoding:     {encoding_format}")
    print(f"Frames:       {len(frames)}")
    print(f"RAW size:     {raw_size}")
    print(f"Actual size:  {actual_size}")
    print(f"Savings:      {(1-actual_size/raw_size)*100:.2f}%")
    file_out = os.path.split(file_in)[-1].replace(".gif", ".thv")

    with open(file_out, "wb") as f:
        f.write(final_payload)
    f.close()

if __name__ == "__main__":
    main()