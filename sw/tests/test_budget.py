import pytest
from helpers import firmware
from pexasm.budget import budget, ticks


def test_bridge_budget():
    spi = firmware('spi_ctrl_m0')
    a,b,c = [budget(spi,8,d,400,128,400) for d in (12,13,25)]
    assert (a['service'],a['finish_bound'],a['safe']) == (384,396,True)
    assert (b['service'],b['pressure'],b['safe']) == (416,105,False)
    assert (c['service'],c['pressure']) == (800,9)
    assert not budget(spi,8,12,400,1,395)['safe']
    assert ticks(firmware('uart_display')) == 70
    with pytest.raises(ValueError):
        ticks(firmware('held0'))
    with pytest.raises(ValueError):
        budget(spi,8,0,400,128,400)
