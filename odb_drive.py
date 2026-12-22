"""Match the long NOR-to-mux net seen in both the 25 and 24.39 ns reports."""
import click
from reader import click_odb


def target(inst, dbu):
    if inst.getMaster().getName() != "sg13cmos5l_nor3_1":
        return False
    net = inst.findITerm("Y").getNet()
    if net is None or net.getBTerms():
        return False
    pins = net.getITerms()
    if len(pins) != 6:
        return False
    if not any(pin.getInst().getMaster().getName() == "sg13cmos5l_mux2_1"
               and pin.getMTerm().getName() == "A1" for pin in pins):
        return False
    xs = [pin.getInst().getBBox().xMin() for pin in pins]
    return max(xs) - min(xs) > 500 * dbu


@click.command()
@click_odb
def size_driver(reader):
    block = reader.block
    dbu = block.getDbUnitsPerMicron()
    matches = [inst for inst in block.getInsts() if target(inst, dbu)]
    if len(matches) != 1:
        raise click.ClickException(f"Expected one long NOR-to-mux net, found {len(matches)}")
    inst = matches[0]
    old = inst.getMaster()
    new = old.getLib().findMaster("sg13cmos5l_nor3_2")
    if new is None:
        raise click.ClickException("No stronger NOR3 in the original cell library")

    def connections():
        return {t.getMTerm().getName(): t.getNet().getName() if t.getNet() else None
                for t in inst.getITerms()}

    before = connections()
    inst.swapMaster(new)
    if inst.getMaster().getName() != new.getName() or connections() != before:
        raise click.ClickException("Driver swap failed or changed pin connectivity")
    print(f"Resized {inst.getName()} on {before['Y']} from {old.getName()} to {new.getName()}")


if __name__ == "__main__":
    size_driver()
