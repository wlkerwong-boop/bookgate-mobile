"""Offline practice from an outline. No answer generation."""
import json


def run(outline):
    if isinstance(outline, str):
        if outline.strip().startswith('{'):
            outline = json.loads(outline)
        else:
            outline = {'branches': [{'name': line.strip('# *-\t ')}
                                    for line in outline.splitlines() if line.strip()]}
    structure = outline.get('structure') or outline
    topics = [b['name'].strip()[:80] for b in structure.get('branches', [])
              if b.get('name', '').strip()][:7]
    if not topics:
        raise ValueError('请先生成主题导图或提供大纲')
    rows = [('复述题', f'不用书里的术语，从「{topics[0]}」讲到「{topics[-1]}」，中间发生了什么？',
             '说清问题、转折和结论，并能指出对应章节。')]
    for topic in topics:
        rows.extend([
            ('自测题', f'「{topic}」成立需要什么条件？举一个反例。', '给出原文位置，指出反例缺少的条件。'),
            ('应用题', f'在你手上的一件事中，怎样试用「{topic}」？', '写明行动、观察指标和停止条件。')])
    return {'questions': [dict(kind=k, question=q, criteria=c, answer='') for k, q, c in rows]}
