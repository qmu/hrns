"""Actual Chromium control for saved-job parent recovery; no model inference."""
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

from playwright.sync_api import sync_playwright
from test_native_web import Server, call


class WebParentRecoveryUiTests(unittest.TestCase):
    def test_fleet_starts_parent_for_existing_job_without_resubmission(self):
        browser_binary = os.environ.get('HRNS_WEB_BROWSER',
            '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        with tempfile.TemporaryDirectory(prefix='hrns-web-recovery-ui-') as directory:
            server = Server(directory, [call('write', {'path': 'recovered.txt', 'content': 'ready'}),
                                        {'role': 'assistant', 'content': 'Completed.'}])
            queue = next((Path(directory) / '.hrns' / 'queues').iterdir())
            blocked = queue / '.hrns' / 'start.lock'
            blocked.mkdir()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=browser_binary,
                        headless=True, args=['--no-sandbox'])
                    try:
                        page = browser.new_page()
                        server.open_ui(page, server.url.geturl())
                        page.locator('#tab-fleet').click()
                        page.locator('#queue-new').click()
                        page.locator('#queue-prompt').fill('Write recovered.txt.')
                        page.locator('#queue-submit').click()
                        page.locator('#queue-message').filter(has_text='ジョブを保存しました。親を起動できません').wait_for()
                        start = page.get_by_role('button', name='親を起動する')
                        start.wait_for(state='visible')
                        jobs = server.api('/api/queue')['jobs']
                        self.assertEqual(len(jobs), 1)
                        original_id = jobs[0]['id']
                        blocked.rmdir();start.click()
                        page.get_by_text('親を起動しました。準備ができ次第、保存したジョブを実行します', exact=False).wait_for()
                        deadline = time.monotonic() + 15
                        while time.monotonic() < deadline:
                            result = server.api('/api/queue/result?id=' + original_id)
                            if result['status'] in ('returned', 'failed', 'unknown'):
                                break
                            time.sleep(.05)
                        self.assertEqual(result['status'], 'returned', result)
                        self.assertEqual((server.root / 'recovered.txt').read_text(), 'ready')
                        self.assertEqual([row['id'] for row in server.api('/api/queue')['jobs']],
                                         [original_id])
                    finally:
                        browser.close()
            finally:
                server.close()
                processes = subprocess.check_output(['ps', '-axo', 'pid=,command='], text=True).splitlines()
                for line in processes:
                    if str(queue) in line and '--daemon' in line:
                        try:
                            os.kill(int(line.strip().split(None, 1)[0]), signal.SIGTERM)
                        except OSError:
                            pass
