#!/usr/bin/env node
'use strict';

const { spawnSync } = require('node:child_process');
const { existsSync } = require('node:fs');
const { dirname, join, resolve } = require('node:path');
const { version } = require('../package.json');

function run(args) {
  if (args.includes('--version') || args.includes('-v')) {
    console.log(version);
    return 0;
  }
  if (args.includes('--help') || args.includes('-h')) {
    console.log(`OpenX Skills ${version} · 需要 Python 3.11+
用法  npx openx-skill@latest [命令] [选项]

  install       安装或重新安装技能和全局 Git 推送检查（默认）
  update        用本次 npx 获取的版本更新已登记的技能和钩子
  doctor        只读检查环境、技能和钩子
  uninstall     卸载 npm 管理的技能和配套钩子
  schedule      每天当地时间 10:00 从 npm 更新
  unschedule    取消 npm 定时更新

  --no-hook     不操作 Git 钩子
  --client      指定 codex、cursor 或 claude，可重复
  --home        将安装和 Git 配置隔离到指定用户目录`);
    return 0;
  }

  const candidates = process.platform === 'win32'
    ? [['python'], ['py', '-3'], ['python3']]
    : [['python3'], ['python'], ['python3.14'], ['python3.13'], ['python3.12'], ['python3.11']];
  const setup = resolve(__dirname, '../scripts/setup.py');
  for (const [exe, ...prefix] of candidates) {
    const probe = spawnSync(exe, [...prefix, '-ISB', '-c',
      'import sys; sys.exit(sys.version_info < (3, 11))'], { stdio: 'ignore', windowsHide: true, timeout: 8000 });
    if (probe.status !== 0) continue;
    // 定时器必须使用系统安装的 npx，不能引用可被清理的 npm 包缓存。
    const cli = process.env.npm_execpath;
    const npx = [
      cli && join(dirname(cli), 'npx-cli.js'),
      join(dirname(process.execPath), 'node_modules/npm/bin/npx-cli.js'),
      resolve(dirname(process.execPath), '../lib/node_modules/npm/bin/npx-cli.js'),
    ].find(path => path && existsSync(path));
    const env = { ...process.env, OPENX_NPM_VERSION: version, OPENX_NODE: process.execPath,
      OPENX_NPX: npx || '' };
    const result = spawnSync(exe, [...prefix, '-B', '-X', 'utf8', setup, ...args],
      { env, stdio: 'inherit', windowsHide: true });
    if (result.error) console.error(result.error.message);
    return result.status ?? 1;
  }
  console.error('OpenX 需要 Python 3.11 或更高版本。请将 Python 加入 PATH 后重试。');
  return 1;
}

process.exitCode = run(process.argv.slice(2));
