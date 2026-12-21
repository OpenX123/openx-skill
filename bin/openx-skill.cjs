#!/usr/bin/env node
'use strict';

const { spawnSync } = require('node:child_process');
const { resolve } = require('node:path');
const { version } = require('../package.json');

function run(args) {
  if (args.includes('--version') || args.includes('-v')) {
    console.log(version);
    return 0;
  }
  if (args.includes('--help') || args.includes('-h')) {
    console.log(`OpenX Skills ${version} · 需要 Python 3.11+
安装  npx -y github:OpenX123/openx-skill
管理  openx [命令] [选项]

  install       安装或重新安装技能和全局 Git 推送检查（默认）
  update        从 GitHub 更新已登记的技能、管理器和钩子
  doctor        只读检查环境、技能和钩子
  workspace     项目资料索引与本地目录，默认只读，可选 check、init、index、prepare 类别
  uninstall     卸载已登记的技能和配套工具
  schedule      每天当地时间 10:00 从 GitHub 更新
  unschedule    取消定时更新

  --channel     stable 跟踪最新正式版（默认），latest 跟踪 main
  --no-hook     不操作 Git 钩子
  --migrate-links  安装时确认将已核验的 OpenX 开发链接迁移为独立副本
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
    const result = spawnSync(exe, [...prefix, '-B', '-X', 'utf8', setup, '--github', ...args],
      { stdio: 'inherit', windowsHide: true });
    if (result.error) console.error(result.error.message);
    return result.status ?? 1;
  }
  console.error('OpenX 需要 Python 3.11 或更高版本。请将 Python 加入 PATH 后重试。');
  return 1;
}

process.exitCode = run(process.argv.slice(2));
