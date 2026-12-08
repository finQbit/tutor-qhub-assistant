import { spawn } from 'node:child_process';
import { watch } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import webpack from 'webpack';
import WebpackDevServer from 'webpack-dev-server';
import configuration from '../webpack.config.cjs';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
process.chdir(root);
const port = Number(process.env.QHUB_ASSISTANT_DEV_PORT || 5173);
const apiPort = Number(process.env.QHUB_ASSISTANT_DEV_API_PORT || 8765);
if (![port, apiPort].every(value => Number.isInteger(value) && value > 0 && value <= 65535) || port === apiPort) {
  throw new Error('Choose two different valid development ports.');
}
const compiler = webpack(configuration);
const frontend = new WebpackDevServer({
  host: '127.0.0.1',
  port,
  static: { directory: path.join(root, 'frontend') },
  hot: true,
  client: { overlay: { errors: true, warnings: false } },
  proxy: { '/api': { target: `http://127.0.0.1:${apiPort}`, logLevel: 'warn' } },
}, compiler);

let backend;
let stopping = false;
let restarting = false;
let reloadTimer;
const watchers = [];

function startBackend() {
  const child = spawn(process.env.QHUB_ASSISTANT_PYTHON || 'python3', ['-u', 'dev/server.py'], {
    cwd: root,
    stdio: 'inherit',
    env: {
      ...process.env,
      PYTHONPATH: [path.join(root, 'src'), process.env.PYTHONPATH].filter(Boolean).join(path.delimiter),
      QHUB_ASSISTANT_DEV_PORT: String(port),
      QHUB_ASSISTANT_DEV_API_PORT: String(apiPort),
    },
  });
  backend = child;
  child.on('error', error => {
    console.error(`Cannot start the development backend: ${error.message}`);
    void stop(1);
  });
  child.on('exit', code => {
    if (!stopping && child === backend) void stop(code || 1);
  });
}

async function waitForBackend() {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (stopping) throw new Error('Development backend stopped.');
    try {
      const response = await fetch(`http://127.0.0.1:${apiPort}/api/dev/context`);
      if (response.ok) return;
    } catch { /* Wait for the Python process to bind. */ }
    await new Promise(resolve => setTimeout(resolve, 150));
  }
  throw new Error('Development backend did not become ready. See its log above.');
}

async function restartBackend() {
  if (stopping || restarting) return;
  restarting = true;
  try {
    const previous = backend;
    backend = undefined;
    if (previous && previous.exitCode === null) {
      await new Promise(resolve => {
        previous.once('exit', resolve);
        previous.kill('SIGTERM');
      });
    }
    startBackend();
    await waitForBackend();
    console.log('Development adapter reloaded.');
  } catch (error) {
    console.error(error.message);
    await stop(1);
  } finally {
    restarting = false;
  }
}

async function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  clearTimeout(reloadTimer);
  watchers.forEach(watcher => watcher.close());
  backend?.kill('SIGTERM');
  await frontend.stop();
  compiler.close(() => process.exit(code));
}

process.once('SIGINT', () => void stop());
process.once('SIGTERM', () => void stop());

try {
  startBackend();
  await waitForBackend();
  for (const directory of ['dev', 'src/tutor_qhub_assistant/lms']) {
    watchers.push(watch(path.join(root, directory), { recursive: true }, (_event, filename) => {
      if (filename?.endsWith('.py')) {
        clearTimeout(reloadTimer);
        reloadTimer = setTimeout(() => void restartBackend(), 200);
      }
    }));
  }
  await frontend.start();
  console.log(`Assistant preview: http://127.0.0.1:${port}`);
} catch (error) {
  console.error(error.message);
  await stop(1);
}
