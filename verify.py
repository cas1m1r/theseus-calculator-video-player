"""Exercise real packaged Z80 instructions with modeled keypad, timer and TI-OS LCD call."""
from build import *
from z80 import Z80Machine
from tivars.types import TIProtectedProgram

def run(blob,expected,keys=(),invert=True):
    assert int.from_bytes(blob[-2:],'little')==sum(blob[55:-2])%65536
    cpu=Z80Machine()
    mem=cpu.memory
    cpu.set_memory_block(0x9d95,blob[76:-2])
    cpu.pc=0x9d95
    cpu.sp=0xf000
    cpu.ix=0x1234
    cpu.iy=0x89f0
    cpu.set_memory_block(cpu.sp,b'\x00\x11')
    cpu.set_breakpoint(0x1100)
    cpu.set_breakpoint(0x28)
    ports={}
    events=iter(keys)
    seen=0
    def write(port,value):
        ports[port&255]=value
    def read(port):
        if port&255==1:
            assert ports[1]==253
            return 255^next(events,0)
        assert port&255==4
        return 32
    cpu.set_input_callback(read)
    cpu.set_output_callback(write)
    for _ in range(1000):
        cpu.run()
        if cpu.pc==0x1100:
            assert seen==len(expected) and cpu.sp==0xf002
            assert (cpu.ix,cpu.iy)==(0x1234,0x89f0)
            assert ports[48]==ports[49]==0 and ports[1]==255
            return
        if cpu.pc==40:
            addr=int.from_bytes(mem[cpu.sp:cpu.sp+2],'little')
            assert bytes(mem[addr:addr+2])==b'\x71\x50'
            assert cpu.hl==0x9872 and ports[48]==66 and ports[49]==0
            t,pixels=expected[seen]
            assert ports[50]==t
            assert bytes(mem[cpu.hl:cpu.hl+768])==bytes(x^(255 if invert else 0) for x in pixels),seen
            seen+=1
            cpu.sp+=2
            cpu.pc=addr+2
            cpu.hl=cpu.de=cpu.bc=cpu.af=0
    raise AssertionError('Timeout')

code=assemble()
demo=Path(__file__).with_name('demo.thv').read_bytes()
ref=inspect(demo)
exe=package(code,demo,loop=True)
assert exe==Path(__file__).with_name('THVPLAY.8xp').read_bytes()
assert bytes(TIProtectedProgram.open(str(Path(__file__).with_name('THVPLAY.8xp'))).data)==exe[74:-2]
run(exe,ref+ref[:1],[0]*10+[64])
run(exe,ref[:1]+ref[:2],[2,0,64])
run(exe,ref[:2],[0,1,0,64])
run(exe,ref[:3],[0,1,0,1,64])
for path in [Path(__file__).with_name('demo.thv'),*map(Path,sys.argv[1:])]:
    data=path.read_bytes()
    assert inspect(data)==ref
    for invert in (False,True):
        run(package(code,data,invert=invert,loop=False),ref,invert=invert)
    print(path,'matches demo, both polarities')
# Test a 128-byte literal, maximum repeats and zero-delta pointer skip.
d=bytes(range(128))
literal=(b'\x7f'+d)*6
zero=b'\xff\0'*6
records=struct.pack('<BBH',1,7,len(literal))+literal+struct.pack('<BBH',2,15,len(zero))+zero
test=demo[:8]+struct.pack('<4H',2,10,len(records),0)+records
run(package(code,test),[(7,d*6),(15,d*6)])
for bad in [demo[:-1],demo[:16]+b'\2'+demo[17:],test[:-2]+b'\x7f\0']:
    try: inspect(bad)
    except ValueError: continue
    raise AssertionError('Accepted invalid file')
print('PASS: playback, controls, stream checks')
