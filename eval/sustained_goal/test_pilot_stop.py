from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from budget import Budget
from live_pilot import campaign_step


class CampaignStop(unittest.TestCase):
    def test_durable_halt_prevents_further_business_input_even_after_controller_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'wallet.sqlite'
            cap=dict(tokens=1000,micro_usd=1000,requests=5)
            prices=dict(input=1,cached=1,cache_write=1,output=1)
            def factory():return Budget(path,prices,cap,cap)
            first=Mock();first.step.return_value=dict(status='event_scored',grade_pass=False)
            self.assertEqual(campaign_step(first,factory,100,10)['status'],'event_scored')
            wallet=factory()
            try:wallet.halt('provider usage unavailable')
            finally:wallet.close()
            restarted=Mock()
            self.assertEqual(campaign_step(restarted,factory,1000,10),dict(status='stopped',reason='campaign_halted'))
            restarted.step.assert_not_called()


if __name__=='__main__':unittest.main()
