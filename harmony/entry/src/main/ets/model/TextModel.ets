/**
 * 文稿纯逻辑：段落解析、字数统计、TXT 字节编码探测。
 * 段落与字数口径与桌面版 core/document_manager.py 一致。
 */
import { util } from '@kit.ArkTS';

/** 每个非空行视为一个自然段；空行折叠丢弃，行首尾空白去除。 */
export function parseParagraphs(text: string): string[] {
  const paragraphs: string[] = [];
  if (text.length === 0) {
    return paragraphs;
  }
  const normalized = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const lines = normalized.split('\n');
  for (let i = 0; i < lines.length; i++) {
    const stripped = lines[i].trim();
    if (stripped.length > 0) {
      paragraphs.push(stripped);
    }
  }
  return paragraphs;
}

/** 统计非空白字符数（用于状态栏展示）。 */
export function countChars(text: string): number {
  if (text.length === 0) {
    return 0;
  }
  return text.replace(/\s+/g, '').length;
}

function decodeWith(encoding: string, bytes: Uint8Array): string {
  try {
    const decoder = util.TextDecoder.create(encoding);
    return decoder.decodeToString(bytes);
  } catch (e) {
    return '';
  }
}

/**
 * 按 BOM → UTF-8 → GB18030 的顺序探测编码并解码。
 * UTF-8 解码结果含替换字符 U+FFFD 时，尝试 GB18030；仍失败则保留 UTF-8 结果。
 */
export function decodeTextBytes(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  if (bytes.length === 0) {
    return '';
  }
  if (bytes.length >= 3 && bytes[0] === 0xEF && bytes[1] === 0xBB && bytes[2] === 0xBF) {
    return decodeWith('utf-8', bytes.subarray(3));
  }
  if (bytes.length >= 2 && bytes[0] === 0xFF && bytes[1] === 0xFE) {
    return decodeWith('utf-16le', bytes.subarray(2));
  }
  if (bytes.length >= 2 && bytes[0] === 0xFE && bytes[1] === 0xFF) {
    return decodeWith('utf-16be', bytes.subarray(2));
  }
  const utf8 = decodeWith('utf-8', bytes);
  if (utf8.indexOf('\uFFFD') < 0) {
    return utf8;
  }
  const gb = decodeWith('gb18030', bytes);
  if (gb.length > 0 && gb.indexOf('\uFFFD') < 0) {
    return gb;
  }
  return utf8;
}
