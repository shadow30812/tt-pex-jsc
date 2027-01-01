"""Independent pad drivers for two-byte volatile memory experiments."""
import cocotb
from cocotb.triggers import ClockCycles
import pexasm
from test import reset, Pex, R
from bench.memories import eeprom, nor
from bench.rtl_partition import StretchMaster
from bench.rtl_autonomy import watch_host, save


async def setup(dut, factory):
    await reset(dut)
    dut.g10.value = 1
    host = Pex(dut)
    sizes = []
    for e, text in enumerate(factory()):
        fw = pexasm.assemble(text)
        sizes.append(len(fw.words))
        await host.load(e,fw.words)
        await host.configure(e,dict(fw.config,CLKDIV_INT=1))
    if factory == eeprom:
        await host.write(R.PIN_OD,3)
        await host.push(0,[0x52])
    await host.enable(3)
    await host.run(1)
    await host.run(0)
    for pin in ([0,1] if factory == eeprom else [13]):
        await host.set_owner(pin,2)
    await ClockCycles(dut.clk,80)
    record = dict(words=sizes,management=[],rows=[])
    monitor = cocotb.start_soon(watch_host(dut,record['management']))
    return record,monitor


@cocotb.test(timeout_time=10,timeout_unit='ms')
async def page(dut):
    record,monitor = await setup(dut,eeprom)
    cells = [255,255]
    for speed in [100000,400000]:
        bus = StretchMaster(sda=dut.sda,sda_o=dut.sda_dev,
                            scl=dut.scl,scl_o=dut.scl_dev,speed=speed)
        await bus.send_start()
        assert await bus.send_byte(0x00)
        await bus.send_stop()
        for offset,data in [(1,[]),(0,[0x5a,0xa5]),(255,[255,0,0xc7]),(2,[speed//2000])]:
            await bus.send_start()
            assert not await bus.send_byte(0xa4)
            assert not await bus.send_byte(offset)
            for index,v in enumerate(data):
                assert not await bus.send_byte(v)
                cells[(offset+index)%2] = v
            await bus.send_start()
            assert not await bus.send_byte(0xa5)
            got = [await bus.recv_byte(i==4) for i in range(5)]
            expected = [cells[(offset+len(data)+i)%2] for i in range(5)]
            assert got == expected
            await bus.send_stop()
            record['rows'].append([speed,offset,data,got])
    monitor.cancel()
    assert not record['management']
    save('page',record)


@cocotb.test(timeout_time=10,timeout_unit='ms')
async def flash(dut):
    record,monitor = await setup(dut,nor)

    async def transfer(request,expected=b''):
        dut.g10.value = 0
        received = []
        for byte in request+bytes(len(expected)):
            await ClockCycles(dut.clk,80)
            rx = 0
            for bit in range(7,-1,-1):
                dut.g8.value = byte>>bit & 1
                await ClockCycles(dut.clk,16+bit%3)
                dut.g9.value = 1
                rx = rx*2+int(dut.g13.value)
                await ClockCycles(dut.clk,16+bit%5)
                dut.g9.value = 0
            received.append(rx)
        await ClockCycles(dut.clk,40)
        dut.g10.value = 1
        await ClockCycles(dut.clk,80)
        got = bytes(received[len(request):])
        record['rows'].append([request.hex(),got.hex()])
        assert got == expected, (request.hex(),got.hex(),expected.hex())

    cells = [255,255]
    for address,value,enable in [(0,0,False),(1,0x5a,True),(0,0x33,True),
                                 (0xffffff,0xf0,True),(2,0xff,True)]:
        addr = address.to_bytes(3,'big')
        await transfer(bytes([6]))
        if not enable:
            await transfer(bytes([4]))
        await transfer(bytes([5]),bytes([2*enable]))
        await transfer(bytes([2])+addr+bytes([value]))
        if enable:
            cells[address%2] &= value
        await transfer(bytes([5]),bytes([0]))
        await transfer(bytes([3])+addr,bytes(cells[(address+i)%2] for i in range(5)))
    monitor.cancel()
    assert not record['management']
    save('flash',record)
