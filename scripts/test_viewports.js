const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const outDir = path.join(__dirname, '..', 'docs', 'screenshots');
if (!fs.existsSync(outDir)) fs.mkdirSync(outDir, { recursive: true });

const chrome = spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', [
  '--headless=new',
  '--remote-debugging-port=9222',
  '--no-sandbox',
  '--disable-gpu',
  'about:blank'
]);

const viewports = [360, 390, 430, 768, 1024, 1280, 1440, 1920];

setTimeout(async () => {
  try {
    const list = await (await fetch('http://localhost:9222/json')).json();
    const page = list.find(p => p.type === 'page');
    const ws = new WebSocket(page.webSocketDebuggerUrl);

    let msgId = 10;
    const send = (method, params = {}) => new Promise((resolve) => {
      const id = ++msgId;
      const handler = (ev) => {
        const data = JSON.parse(ev.data);
        if (data.id === id) {
          ws.removeEventListener('message', handler);
          resolve(data.result);
        }
      };
      ws.addEventListener('message', handler);
      ws.send(JSON.stringify({ id, method, params }));
    });

    ws.addEventListener('open', async () => {
      await send('Page.enable');
      await send('Runtime.enable');

      console.log('--- Testing Responsive Viewports for Horizontal Overflow ---');
      for (const width of viewports) {
        await send('Emulation.setDeviceMetricsOverride', {
          width,
          height: 800,
          deviceScaleFactor: 1,
          mobile: width < 768
        });
        await send('Page.navigate', { url: 'http://localhost:5173/' });
        await new Promise(r => setTimeout(r, 600));
        const res = await send('Runtime.evaluate', {
          expression: '({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth, overflow: document.documentElement.scrollWidth > window.innerWidth })',
          returnByValue: true
        });
        const val = res?.result?.value;
        console.log(`Viewport ${width}px: scrollWidth=${val?.scrollWidth}, innerWidth=${val?.innerWidth}, overflow=${val?.overflow ? 'FAIL' : 'PASS'}`);
      }

      console.log('--- Capturing Required Visual Review Screenshots ---');
      const capture = async (name, url, isDark = false, width = 1280, height = 800, isMobile = false) => {
        await send('Emulation.setDeviceMetricsOverride', {
          width,
          height,
          deviceScaleFactor: 1,
          mobile: isMobile
        });
        await send('Page.navigate', { url: 'http://localhost:5173' + url });
        await new Promise(r => setTimeout(r, 500));
        await send('Runtime.evaluate', {
          expression: `
            localStorage.setItem('nivora-theme', '${isDark ? 'dark' : 'light'}');
            document.documentElement.classList.toggle('dark', ${isDark});
            document.documentElement.dataset.theme = '${isDark ? 'dark' : 'light'}';
          `
        });
        await new Promise(r => setTimeout(r, 600));
        const snap = await send('Page.captureScreenshot', { format: 'png' });
        if (snap?.data) {
          const filePath = path.join(outDir, name);
          fs.writeFileSync(filePath, Buffer.from(snap.data, 'base64'));
          console.log(`Captured ${name} (${(snap.data.length / 1024).toFixed(1)} KB)`);
        }
      };

      // Set logged in user for authenticated routes
      const setSession = async () => {
        await send('Runtime.evaluate', {
          expression: `localStorage.setItem('nivora_user', JSON.stringify({ user_id: 'usr_enterprise_demo', email: 'sec_admin@apex.corp', name: 'Dr. Jordan Hayes', organization: 'Apex CyberSystems Inc.' }));`
        });
      };

      await capture('landing_light.png', '/', false, 1280, 800);
      await capture('landing_dark.png', '/', true, 1280, 800);
      await capture('login.png', '/login', false, 1280, 800);
      await capture('register.png', '/register', false, 1280, 800);

      await setSession();
      await capture('dashboard_light.png', '/dashboard', false, 1280, 800);
      await capture('dashboard_dark.png', '/dashboard', true, 1280, 800);
      await capture('face_enrollment.png', '/enroll-face', false, 1280, 800);
      await capture('voice_enrollment.png', '/enroll-voice', false, 1280, 800);
      await capture('auth_console.png', '/auth', true, 1280, 800);
      await capture('history.png', '/history', false, 1280, 800);
      await capture('integrations.png', '/integrations', false, 1280, 800);
      await capture('mobile_dashboard.png', '/dashboard', false, 390, 844, true);
      await capture('mobile_auth_console.png', '/auth', true, 390, 844, true);

      console.log('All screenshots captured successfully in docs/screenshots/');
      chrome.kill();
      process.exit(0);
    });
  } catch (e) {
    console.error('Capture script error:', e);
    chrome.kill();
    process.exit(1);
  }
}, 1500);
