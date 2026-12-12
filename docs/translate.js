(function () {
  'use strict';

  const CJK = /[\u4e00-\u9fa5]/g;
  const WORD = /[A-Za-z][A-Za-z'\-]+/g;
  const NUM = /\d[\d,.]*/g;
  const ACRONYM = /\b[A-Z]{2,6}\b/g;
  const ROMAN = /^(?=[IVXLCDM])M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$/;
  const QUOTE = /["“”「」]/g;
  const NEG_EN = /\b(not|never|no|nothing|none|without|hardly|barely|isn't|aren't|don't|doesn't|didn't|won't|can't|cannot|nor)\b/i;
  const NEG_ZH = /[不没无未别非]/g;
  const NEG_ANY_EN = /\b(not|never|no|nothing|none|nobody|nowhere|neither|nor|without|hardly|barely|scarcely|cannot|unable|impossible|refuse[sd]?|fail(?:s|ed)?|absent|denied?|denies)\b|n't\b/i;
  const VARIANT_NOTE = /[（(]?(?:一作|一本作|或作|原作|當作)[「『"][^」』"]{0,8}[」』"]/g;
  const ZH_NEG_FALSE = ['不过', '不仅', '不但', '不论', '不管', '不断', '不久', '不少', '不同', '不禁', '不由得', '无比', '无论', '无数', '无疑', '无妨', '无所谓', '无奈', '非常', '非但', '是非', '别人', '别的', '别处', '特别', '分别', '区别', '告别', '类别', '级别', '性别', '个别', '识别', '辨别', '差别', '离别', '派别', '未来', '未必', '未免', '莫大', '莫非'];
  const NEG_ALT_ZH = /[才仅只]|除非|否则|要不|差一点|几乎|难以|谈何|岂/;
  const EDIT_MARK = /此处删除|删除此段|[（(【]\s*(?:删除|省略|待补|TODO|略)\s*[）)】]|\[删除\]/;
  const ZH_NEG_DOUBLE = /非[^，。；！？]{0,10}不可|不[可不没能会]不|无不|没有不|未尝不|未必不|并非不|不曾不/g;
  const CN_VAL = { 零: 0, 〇: 0, 一: 1, 二: 2, 两: 2, 兩: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9 };
  const CN_MUL = { 十: 10, 百: 100, 千: 1000 };
  const CN_DIGIT = '零一二三四五六七八九';
  const CN_UNIT = ['', '十', '百', '千'];
  const CN_NUM_FALSE = new Set(['十分', '一点', '万一', '千万', '一般', '一切', '一样', '一起', '一定', '一边', '一时', '一些', '一向', '一贯', '一再', '一番', '一旦', '一致', '一共', '两下', '一點', '一樣', '一邊']);

  const matches = (text, re) => String(text || '').match(re) || [];
  const cjkLen = (text) => matches(text, CJK).length;
  const wordLen = (text) => matches(text, WORD).length;
  const tokens = (text) => cjkLen(text) + wordLen(text);
  const cjkMajority = (text) => cjkLen(text) > wordLen(text);
  const paragraphs = (text) => String(text || '').trim().split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
  const nums = (text) => new Set(matches(text, NUM).map((n) => n.replace(/[,.]+$/, '')));

  function under10000(value) {
    let out = '';
    let zero = false;
    for (let i = 3; i >= 0; i -= 1) {
      const digit = Math.floor(value / (10 ** i)) % 10;
      if (digit === 0) {
        zero = Boolean(out);
        continue;
      }
      if (zero) out += '零';
      zero = false;
      out += CN_DIGIT[digit] + CN_UNIT[i];
    }
    return out || '零';
  }

  function numCn(n) {
    const forms = new Set([n]);
    if (!/^\d+$/.test(n) || n.length > 8) return forms;
    const value = Number(n);
    if (value < 10) return forms;
    if (value < 10000) {
      const zh = under10000(value);
      forms.add(zh);
      if (zh.startsWith('二')) forms.add('两' + zh.slice(1));
      forms.add(zh.replace('一十', '十'));
    }
    forms.add([...n].map((c) => CN_DIGIT[Number(c)]).join(''));
    return forms;
  }

  function cnToInt(s) {
    let total = 0;
    let section = 0;
    let number = 0;
    for (const ch of s) {
      if (Object.hasOwn(CN_VAL, ch)) number = CN_VAL[ch];
      else if (Object.hasOwn(CN_MUL, ch)) {
        section += (number || 1) * CN_MUL[ch];
        number = 0;
      } else if ('万萬'.includes(ch)) {
        total += (section + number) * 10000;
        section = 0;
        number = 0;
      } else return null;
    }
    return total + section + number;
  }

  function cnNums(text) {
    const out = new Set();
    for (const s of matches(text, /[零〇一二三四五六七八九十百千萬万两兩]+/g)) {
      if (CN_NUM_FALSE.has(s) || s.length < 2) continue;
      if (/^[零〇一二三四五六七八九]{4}$/.test(s) && '一二〇零九'.includes(s[0])) {
        out.add([...s].map((c) => String(CN_VAL[c])).join('').replace(/^0+/, '') || '0');
      } else if (/[十百千萬万]/.test(s)) {
        const value = cnToInt(s);
        if (value !== null && value >= 10) out.add(String(value));
      }
    }
    return out;
  }

  function acronyms(text) {
    return new Set(matches(text, ACRONYM).filter((a) => !ROMAN.test(a)));
  }

  function numInOut(n, out) {
    if (out.includes(n)) return true;
    const value = Number(n);
    return Number.isFinite(value) && out.includes(value.toLocaleString('en-US'));
  }

  function zhNegCount(text) {
    let t = String(text || '').replace(ZH_NEG_DOUBLE, '　');
    for (const word of ZH_NEG_FALSE) t = t.replaceAll(word, '　');
    return matches(t, NEG_ZH).length;
  }

  function glossaryFrom(text) {
    const glossary = {};
    for (const line of String(text || '').split('\n')) {
      if (!line.trim()) continue;
      const at = line.indexOf('=');
      const source = at < 0 ? '' : line.slice(0, at).trim();
      const target = at < 0 ? '' : line.slice(at + 1).trim();
      if (!source || !target) throw new Error('词表请按「原词=固定译法」填写，每行一条。');
      glossary[source] = target;
    }
    return glossary;
  }

  function check(sourceParagraphs, output, glossary = {}, direction = 'en2zh') {
    const errors = [];
    const out = Array.isArray(output) ? output.join('\n\n') : String(output || '');
    const ps = paragraphs(out);
    if (!ps.length) return ['空输出'];
    if (ps.length !== sourceParagraphs.length) errors.push(`段数 ${ps.length}≠${sourceParagraphs.length}`);
    const srcZh = cjkMajority(sourceParagraphs.slice(0, 20).join(' '));
    let srcUnits;
    let outUnits;
    let lo;
    let hi;
    if (direction === 'zh2en') {
      srcUnits = sourceParagraphs.reduce((n, p) => n + cjkLen(p), 0);
      outUnits = wordLen(out);
      lo = 0.20;
      hi = 2.60;
    } else {
      srcUnits = sourceParagraphs.reduce((n, p) => n + tokens(p), 0);
      outUnits = cjkLen(out);
      [lo, hi] = srcZh ? [0.5, 2.2] : [0.9, 3.0];
    }
    const ratio = outUnits / Math.max(srcUnits, 1);
    if (ratio < lo || ratio > hi) errors.push(`字数比 ${ratio.toFixed(2)}`);
    if (direction === 'zh2en') {
      const left = cjkLen(out);
      if (left >= 8 && left / Math.max(left + wordLen(out), 1) > 0.15) errors.push(`中文残留 ${left} 字`);
    } else if (/([A-Za-z]{3,}\s+){8,}/.test(out)) errors.push('英文残留');
    if (EDIT_MARK.test(out)) errors.push('出现删改标记');

    let numBlank = 0;
    let negMiss = 0;
    let short = 0;
    let acronymMiss = 0;
    let quoteDiff = 0;
    sourceParagraphs.forEach((source, i) => {
      const target = ps[i] || '';
      const sourceQuotes = direction === 'zh2en' ? source.replace(VARIANT_NOTE, '　') : source;
      if (direction === 'zh2en') {
        const required = new Set([...nums(source), ...cnNums(source)]);
        if ([...required].some((n) => !numInOut(n, target))) numBlank += 1;
        if (zhNegCount(source) >= 2 && !NEG_ANY_EN.test(target)) negMiss += 1;
        const sw = cjkLen(source);
        if (sw > 40 && wordLen(target) < sw * 0.30) short += 1;
      } else {
        const sourceNums = nums(source);
        const targetHasNumber = nums(target).size || [...sourceNums].some((n) => n.length <= 6 && [...numCn(n)].some((form) => target.includes(form)));
        if (sourceNums.size && !targetHasNumber) numBlank += 1;
        if (!cjkMajority(source) && NEG_EN.test(source) && !(matches(target, NEG_ZH).length || NEG_ALT_ZH.test(target))) negMiss += 1;
        const ew = tokens(source);
        if (ew > 25 && cjkLen(target) < ew * 0.55) short += 1;
      }
      const missing = [...acronyms(source)].filter((a) => !acronyms(target).has(a));
      if (missing.length) acronymMiss += 1;
      const qe = Math.floor(matches(sourceQuotes, QUOTE).length / 2);
      const qz = Math.floor(matches(target, QUOTE).length / 2);
      if (qe >= 1 && qz === 0) quoteDiff += 1;
    });

    const n = Math.max(sourceParagraphs.length, 1);
    const bad = (count, floor = 1) => direction === 'zh2en'
      ? count >= Math.max(2, floor) && count / n > 0.15
      : count >= floor && count / n > 0.1;
    if (bad(numBlank)) errors.push(`整段数字缺失 ${numBlank} 段`);
    if (bad(negMiss)) errors.push(`否定缺失 ${negMiss} 段`);
    if (bad(short)) errors.push(`段落过短 ${short} 段（疑似截断）`);
    if (bad(acronymMiss)) errors.push(`缩写丢失 ${acronymMiss} 段`);
    if (bad(quoteDiff)) errors.push(`引语数量不符 ${quoteDiff} 段`);
    for (const canonical of Object.values(glossary)) {
      const variants = canonical.split(/[/／]/).filter(Boolean);
      const seen = variants.filter((v) => out.includes(v));
      if (variants.length > 1 && seen.length > 1) errors.push('术语未锁定 ' + seen.map((v) => `${v}×${out.split(v).length - 1}`).join('/'));
    }
    return errors;
  }

  const RULES_EN2ZH = `你是给中文出版社做非虚构翻译的中译者。

【硬规则】
1. 段落数与输入完全一致（N 段），顺序不变；只输出中文段落，段间空一行，不要编号、不要解释。
2. 事实、数字、人名、书名、研究结论不许改、不许删、不许补。直接引语保留引号。
3. 数字用阿拉伯数字；年代写「20 世纪 50 年代」。
4. 否定不得丢：not / never / no / nothing / without / hardly，中文必须有对应的否定词。
5. 引语标点：英文 "...", he said 译作「……。」他说，不要把英文逗号照搬。
6. 列表编号（1. 2. 3.）单独成段时原样保留。
7. 一段之内最多一个四字成语；禁用网络腔（咱们、大伙儿、实锤、拉满）。
8. 假定原作者是中国人：这句话她会怎么说？念出声不绊嘴才算过。
9. 不许露翻译痕迹：的的不休、被字句滥用、人们、……之一、关于……、当……的时候、进行、作出、加以。
10. 术语按词表，一次锁定，全篇不换。
11. 人名、地名、学校名、机构名一律音译，有通行译名的用通行译名；缩写、法案编号、文献引注和书名原文可以留英文。
12. 引号统一用中文双引号“……”，分号、破折号用中文全角。
13. 宁可把抽象名词拆成动宾短语，也不要留“××性／××化”的空壳词。

【词表】
{glossary}`;

  const RULES_ZH2EN = `你是给英语出版社做中文作品英译的译者。读者是英语母语者，不是学中文的人。

【硬规则】
1. 段落数与输入完全一致（N 段），顺序不变；只输出英文段落，段间空一行，不要编号、不要解释。
2. 事实、数字、人名、书名、研究结论不许改、不许删、不许补。直接引语保留引号。
3. 数字一律用阿拉伯数字；年代写「the 1950s」「the 3rd century BC」。
4. 否定不得丢：不 / 没 / 无 / 未 / 别 / 非 → not / never / no / nothing / without / hardly。「不得不」译成 must / had to。
5. 引语标点用英文：中文「……」译作 "..."，句中引语标点按英文习惯。
6. 列表编号（1. 2. 3.）单独成段时原样保留。
7. 禁用中式英语：不按中文语序逐字搬，不省略主语，不堆叠动词名词化和 the，量词不译。
8. 假定原作者是英语母语者，句子必须自然、完整。
9. 不增补 As we all know / It is well known，不堆 one of the most important，不生硬直译成语。
10. 术语按词表，一次锁定，全篇不换。
11. 人名、地名、机构名用通行英译；没有通行译法的用汉语拼音。已有公认英译的不改。
12. 书名有通行英译用通行的；成语、典故译意不译字。
13. 中文流水句按英文习惯断句，但不许改变信息块：一段还是那一段。

【词表】
{glossary}`;

  function promptFor(sourceParagraphs, glossary, direction) {
    const rules = direction === 'zh2en' ? RULES_ZH2EN : RULES_EN2ZH;
    const glossaryText = Object.entries(glossary).map(([term, value]) => `${term} ${value}`).join('\n') || '（无）';
    const target = direction === 'zh2en' ? '英文' : '中文';
    const targetHint = direction === 'zh2en' ? 'English' : 'Simplified Chinese, not English';
    return rules.replace('{glossary}', glossaryText)
      + `\n\n【本次任务】共 ${sourceParagraphs.length} 段，请输出 ${sourceParagraphs.length} 段${target}。\n\n【原文】\n`
      + sourceParagraphs.join('\n\n')
      + `\n\nTranslate the source into ${targetHint}. Return only the translation now.`;
  }

  function validate(source, direction, terms) {
    if (!['en2zh', 'zh2en'].includes(direction)) throw new Error('请选择翻译方向。');
    const sourceParagraphs = paragraphs(source);
    if (!sourceParagraphs.length) throw new Error('请输入原文。');
    if (source.length > 5500 || sourceParagraphs.length > 40 || sourceParagraphs.reduce((n, p) => n + tokens(p), 0) > 1800) {
      throw new Error('每次最多 5,500 字符、40 段和 1,800 词，请拆成短段。');
    }
    return { sourceParagraphs, glossary: glossaryFrom(terms) };
  }

  async function complete(baseUrl, key, model, prompt) {
    let url;
    try {
      url = new URL(baseUrl);
    } catch {
      throw new Error('模型接口地址无效。');
    }
    if (url.protocol !== 'https:' && !['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname)) {
      throw new Error('模型接口须用 HTTPS；HTTP 只允许本机回环地址。');
    }
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 180000);
    try {
      const response = await fetch(url.href.replace(/\/+$/, '') + '/chat/completions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...(key ? { Authorization: `Bearer ${key}` } : {}) },
        body: JSON.stringify({ model, messages: [{ role: 'user', content: prompt }], temperature: 0, stream: false }),
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(`模型服务请求失败（HTTP ${response.status}）。`);
      const data = await response.json();
      const text = data.choices?.[0]?.message?.content;
      if (typeof text !== 'string') throw new Error('模型服务返回格式不完整。');
      if (/usage limit|rate limit|quota exceeded|too many requests/i.test(text)) throw new Error('模型服务额度或速率受限。');
      return text;
    } catch (error) {
      if (error.name === 'AbortError') throw new Error('模型请求超时，请检查服务状态或缩短原文。');
      if (error instanceof TypeError) throw new Error('无法连接模型服务；请检查网络、接口地址和浏览器跨域设置。');
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }

  async function run({ source, direction, terms = '', baseUrl = 'https://api.deepseek.com/v1', key = '', model = 'deepseek-chat' }) {
    const { sourceParagraphs, glossary } = validate(source, direction, terms);
    if (!model.trim()) throw new Error('请填写模型名。');
    const prompt = promptFor(sourceParagraphs, glossary, direction);
    let target = await complete(baseUrl, key.trim(), model.trim(), prompt);
    if (!target.trim()) target = await complete(baseUrl, key.trim(), model.trim(), prompt);
    let errors = check(sourceParagraphs, target, glossary, direction);
    if (errors.some((e) => e.startsWith('段数'))) {
      target = await complete(baseUrl, key.trim(), model.trim(), prompt + `\n\n【提醒】只输出 ${sourceParagraphs.length} 段译文，段间空一行，不并段、不拆段。`);
      errors = check(sourceParagraphs, target, glossary, direction);
    }
    if (errors.length) {
      const error = new Error('译文未过机械闸门：' + errors.join('；'));
      error.gateErrors = errors;
      throw error;
    }
    return { text: target.trim(), errors: [], paragraphs: sourceParagraphs.length };
  }

  window.BookgateTranslate = { check, run, paragraphs, glossaryFrom };
})();
