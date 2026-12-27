"""The static landing page replays one chat attempt, even after changing receipts."""
from html import unescape
import json
import re
import shutil
import subprocess

import pytest

from examples.receipt_replay import chat_replay
from weflow_site.home_renderer import render_home_html


def _page():
    return render_home_html([], {"weflow_version": "test"})


def _options(html):
    return [
        (dict(re.findall(r'([a-z-]+)="([^"]*)"', attrs)), unescape(label))
        for attrs, label in re.findall(r'<input (type="radio" [^>]*)><span>([^<]*)</span>', html)
    ]


def test_home_replay_matches_source_and_preserves_entry_points():
    html = _page()
    assert html.index('id="reply-replay"') < html.index('id="demo"')
    assert 'id="reply-result" aria-live="polite" aria-atomic="true"' in html
    assert 'blob/main/DEPLOY.md' in html and 'weflow-harness.html#deployment-replay' in html
    assert 'id="expand-lab-btn"' in html and 'id="open-lab"' in html
    assert 'Simulated chat' in html and 'Nothing is sent' in html
    replay = chat_replay()
    assert replay['queue_entries'] == 1
    attempt = replay['attempt']
    assert attempt['request_id'] + ' queued' in html and attempt['body'] in html
    options = _options(html)
    assert [attrs['value'] for attrs, _ in options] == ['timeout', 'other_request', 'match']
    for attrs, label in options:
        assert attrs['name'] == 'receipt' and attrs['aria-controls'] == 'reply-result'
        sample = replay['observations'][attrs['value']]
        expected = sample['attempt']['request_id'] + ' · ' + sample['status']
        assert label == ('Timeout' if sample['status'] == 'unknown' else expected)
        assert attrs['data-verdict'] == {
            'unconfirmed': 'Wait for r1.',
            'mismatch': 'Check r1 first.',
            'send_recorded': 'No need to resend.',
        }[sample['decision']]


@pytest.mark.skipif(not shutil.which("node"), reason="Node is needed to exercise the inline handler")
def test_home_replay_updates_on_change_and_history_restore():
    html = _page()
    script = html.split('id="reply-replay"', 1)[1].split('<script>', 1)[1].split('</script>', 1)[0]
    options = [
        dict(verdict=attrs['data-verdict'], reason=attrs['data-reason'])
        for attrs, _ in _options(html)
    ]
    # The handler has only the fieldset, status output and pageshow event available.
    harness = """
    const vm = require('node:vm'), assert = require('node:assert/strict');
    const cases = JSON.parse(process.argv[1]);
    let selected = 0, output;
    const field = {
      hidden: true,
      querySelector(selector) { assert.equal(selector, 'input:checked'); return { dataset: cases[selected] }; },
      addEventListener(name, handler) { this[name] = handler; }
    };
    const window = {addEventListener: field.addEventListener};
    const document = {
      querySelector(selector) { assert.equal(selector, '#reply-replay fieldset'); return field; },
      getElementById(id) {
        assert.equal(id, 'reply-result');
        return {replaceChildren(a, b) { output = a.textContent + b; }};
      },
      createElement(tag) { assert.equal(tag, 'strong'); return {}; }
    };
    vm.runInNewContext(require('node:fs').readFileSync(0,'utf8'), {document, window});
    assert.equal(field.hidden, false);
    for (selected of [1, 2, 0, 2]) {
      if (selected === 0) window.pageshow(); else field.change();
      assert.equal(output, cases[selected].verdict + ' ' + cases[selected].reason);
    }
    """
    subprocess.run(
        [shutil.which("node"), "-e", harness, json.dumps(options)], input=script, text=True, check=True
    )
