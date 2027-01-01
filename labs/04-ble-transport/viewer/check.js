(() => {
  fixture = true;
  const now = performance.now();
  const assert = (ok) => {
    if (!ok) throw Error('viewer check');
  };
  const fixtureProfile = [390, 6, 8, 9, 13, 9, 15, 1, 50, 80, 250, 10, 20];
  accept({ initial: fixtureProfile, defaults: fixtureProfile }, now);
  $('transport').selectedIndex = 2;
  accept({ bounds: [1024, 1024], max: 4, profile: fixtureProfile, transport: 'compare' }, now);
  for (let i = 0; i < 30; i++)
    for (const source of ['usb', 'ble']) {
      const offset = source === 'usb' ? 0 : 18;
      accept(
        {
          source,
          us: 10000 * i,
          seq: i + 1,
          mode: 0,
          cycle: 9,
          retry: 0,
          lost: 0,
          points: [
            [0, 1, 1, 300 + i * 9 - offset, 200 + i * 5, 2500, 5],
            [2, 3, 1, 680 - i * 6 + offset, 800 - i * 3, 1750, 3],
          ],
        },
        now - 435 + i * 15,
      );
    }
  accept(
    {
      stats: {
        poll: { period_ms: 8, lp2: 250 },
        link: { reason: 'All', interval_ms: 18.75, mtu: 185, depth: 2, epoch: 1 },
        seq: { usb: 30, ble: 29 },
        pair: 29,
        rate: 98,
        bleHz: 90,
        jitter: 5.5,
        delta: { n: 30, median: 8, p95: 14 },
        reads: Array.from({ length: 50 }, (_, i) => 10 + Math.sin(i)),
        hist: [20, 4, 1, 21, 11, 5, 2, 0, 0],
        plot: Array.from({ length: 60 }, (_, i) => ((i * 7) % 15) - 1),
        totals: { usb_lost: 1, ble_lost: 2 },
      },
    },
    now,
  );
  render(now, true);
  assert(
    turns === 2 &&
      points.length === 2 &&
      overlay.length === 2 &&
      $('gaps').textContent === '1 · 2' &&
      $('match').textContent === '#29',
  );
  const blue = overlay;
  accept({ source: 'ble', points: [[0, 1, 3, 1, 1, 2, 1], blue[1]] }, now);
  assert(overlay.length === 1 && overlay[0][1] === 3 && points.length === 2);
  const rejected = { cancelled: true, error: 'palm', points: [[2, 3, 4, 1, 1, 2, 1]], retry: 0, lost: 0 };
  accept({ ...rejected, source: 'ble' }, now);
  assert(!overlay.length && points.length === 2);
  accept({ ...rejected, source: 'usb' }, now);
  assert(!points.length && !paths.size);
  points = blue;
  overlay = blue;
  render(now + 300, true);
  assert(!overlay.length && !points.length);
  points = blue;
  overlay = blue;
  lastOK = lastRx = blueOK = now;
  render(now, true);
  set('state', 'Fixture');
  set('link', 'Simulated notifications');
  assert($('split').value === '8' && $('palm').value === '15');
  $('release').value = 11;
  assert(settings()[5] === 11);
  $('threshold').value = 10;
  $('threshold').dispatchEvent(new Event('change'));
  assert(settings()[5] === 9);
  $('fastPreset').click();
  assert(settings().join() === '390,6,8,9,13,9,15,1,50,80,250,10,20');
  tabs(false, false, true);
  assert(!$('idlePanel').hidden && $('estimate').textContent === '30 s');
  loadIdle([1, 25, 65, 210, 35, 180]);
  assert($('estimate').textContent === '3m 35s');
  assert(settings().slice(7).join() === '1,25,65,210,35,180');
  $('idleReset').click();
  assert(settings().slice(7).join() === fixtureProfile.slice(7).join());
  tabs(false);
  stats.totals = { samples: 21, retries: 5, retry_failed: 1, immediate: 4 };
  retryCounts(stats.totals);
  assert(
    $('retry').textContent === '5' &&
      $('recovered').textContent === '4' &&
      $('failed').textContent === '1',
  );
  $('clearRetries').click();
  assert($('reads').textContent === '0' && $('retry').textContent === '0');
  retryCounts({ samples: 24, retries: 7, retry_failed: 2, immediate: 6 });
  assert(
    $('retry').textContent === '2' &&
      $('immediate').textContent === '2' &&
      $('failed').textContent === '1',
  );
  return 'overlay passed';
})();
