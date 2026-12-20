"""Validate a THV1 stream, assemble the player and create a TI protected program."""
import argparse, re, struct, subprocess, tempfile, sys, shutil
from pathlib import Path

def require(condition, message):
    if not condition:
        raise ValueError(message)

def inspect(data):
    require(len(data)>=16, 'Short global header')
    magic,w,h,bpp,flags,count,tick,size,res = struct.unpack_from('<4s4B4H',data)
    require((magic,w,h,bpp)==(b'THV1',96,64,1),'Expected monochrome 96x64 THV1')
    require(flags in (0,1) and tick==10 and res==0 and count>0,'Invalid flags, timing, reserved or count')
    require(size==len(data)-16,'Incorrect record total')
    frames=[]
    pos=16
    for idx in range(count):
        err=f'Frame {idx}: '
        require(pos+4<=len(data),err+'short header')
        mode,ticks,n=struct.unpack_from('<BBH',data,pos)
        pos+=4
        require(mode in (0,1,2) and ticks and (idx or mode!=2),err+'bad mode or timing')
        end=pos+n
        require(end<=len(data),err+'short payload')
        if mode==0:
            require(n==768,err+'RAW size')
            out=data[pos:end]
            pos=end
        else:
            out=bytearray()
            while pos<end:
                ctl=data[pos]
                pos+=1
                length=(ctl&127)+1
                take=1 if ctl&128 else length
                require(pos+take<=end and len(out)+length<=768,err+'invalid RLE run')
                out.extend(data[pos:pos+take]*(length if ctl&128 else 1))
                pos+=take
            require(len(out)==768,err+'incomplete framebuffer')
            if mode==2:
                out=bytes(a^b for a,b in zip(frames[-1][1],out))
        frames.append((ticks,bytes(out)))
    require(pos==len(data),'Unclaimed trailing records')
    return frames

def assemble():
    with tempfile.TemporaryDirectory() as tmp:
        output=Path(tmp)/'player.bin'
        exe=shutil.which('pyz80') or str(Path(sys.executable).with_name('pyz80'))
        subprocess.run([exe,'--obj='+str(output),str(Path(__file__).with_name('player.asm'))],check=True)
        return output.read_bytes()

def package(code,data,name='THVPLAY',invert=True,loop=None):
    inspect(data)
    require(re.fullmatch('[A-Z][A-Z0-9]{0,7}',name),'Use 1-8 uppercase letters or digits, letter first')
    if loop is not None:
        data=data[:7]+bytes([int(loop)])+data[8:]
    # The final byte of the stub holds polarity. All stream offsets stay intact.
    body=b'\xbb\x6d'+code[:-1]+bytes([int(invert)])+data
    require(len(body)<=8811,f'Program too large ({len(body)} bytes). THV budget {8811-len(code)-2} bytes.')
    word=lambda v: struct.pack('<H',v)
    var=word(len(body))+body
    entry=struct.pack('<HHB8sBBH',13,len(var),6,name.encode(),0,0,len(var))+var
    return b'**TI83F*\x1a\x0a\x00'+b'Theseus THV1'.ljust(42,b'\0')+word(len(entry))+entry+word(sum(entry)&65535)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video',type=Path)
    p.add_argument('--name',default='THVPLAY')
    p.add_argument('--loop',action='store_true',default=None,help='force loop, otherwise honor file')
    p.add_argument('--one-black',action='store_true',help='input uses 1 for black (default 1 for bright)')
    args=p.parse_args()
    data=args.video.read_bytes()
    blob=package(assemble(),data,args.name,not args.one_black,args.loop)
    path=Path(args.name+'.8xp')
    path.write_bytes(blob)
    print(path,len(blob),'bytes,',len(inspect(data)),'frames')
