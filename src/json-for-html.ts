/** 文件说明: 序列化 HTML script 内的 JSON，保持原值并防止提前关闭标签。 */
const htmlJsonEscapes: Record<string, string> = {
  '<': '\\u003c',
  '>': '\\u003e',
  '&': '\\u0026',
  '\u2028': '\\u2028',
  '\u2029': '\\u2029',
};

export function serializeJsonForHtml(value: unknown) {
  return JSON.stringify(value).replace(/[<>&\u2028\u2029]/gu, character => htmlJsonEscapes[character]);
}
