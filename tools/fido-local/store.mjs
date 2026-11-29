import { mkdirSync, readFileSync, renameSync, writeFileSync, openSync, closeSync, unlinkSync, realpathSync } from 'node:fs';
import { dirname, basename, join, resolve } from 'node:path';

// One server owns a data file for its entire lifetime, including read-only periods.
export function acquireDataFile(file) {
  const absolute = resolve(file);
  mkdirSync(dirname(absolute), { recursive: true, mode: 0o700 });
  let canonical = join(realpathSync(dirname(absolute)), basename(absolute));
  try { canonical = realpathSync(canonical); } catch (error) { if (error.code !== 'ENOENT') throw error; }
  const lock = `${canonical}.lock`;
  let fd;
  try { fd = openSync(lock, 'wx', 0o600); }
  catch (error) {
    if (error.code === 'EEXIST') throw new Error(`数据文件已被另一实例使用：${canonical}。先关闭该实例；如曾异常退出，确认所有实例已停止后再移走 ${lock}`);
    throw error;
  }
  try { writeFileSync(fd, `${process.pid}\n`); }
  catch (error) { closeSync(fd); unlinkSync(lock); throw error; }
  let held = true;
  const release = () => {
    if (!held) return;
    held = false; process.removeListener('exit', release);
    closeSync(fd); unlinkSync(lock);
  };
  process.once('exit', release);
  return { file: canonical, release };
}

export class FileStore {
  constructor(file) {
    this.file = file;
    this.state = { version: 1, users: [] };
    try {
      const state = JSON.parse(readFileSync(file, 'utf8'));
      if (state.version !== 1 || !Array.isArray(state.users)
        || state.users.some((u) => typeof u.username !== 'string' || typeof u.id !== 'string' || !Array.isArray(u.credentials)
          || u.credentials.some((c) => typeof c.id !== 'string' || typeof c.publicKey !== 'string'
            || !Number.isSafeInteger(c.counter) || c.counter < 0))) throw new Error('结构不正确');
      this.state = state;
    } catch (error) {
      if (error.code !== 'ENOENT') throw new Error(`数据文件无法读取，请保留原文件并检查：${file} (${error.message})`);
    }
  }
  read() { return structuredClone(this.state); }
  update(change) {
    const next = this.read();
    const result = change(next);
    mkdirSync(dirname(this.file), { recursive: true, mode: 0o700 });
    const temp = `${this.file}.tmp`;
    writeFileSync(temp, `${JSON.stringify(next, null, 2)}\n`, { mode: 0o600 });
    renameSync(temp, this.file);
    this.state = next;
    return result;
  }
}
