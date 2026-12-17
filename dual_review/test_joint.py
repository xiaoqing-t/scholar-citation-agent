"""Joint evidence regression tests. The synthetic inputs do not count as evaluation data."""
import json
from pathlib import Path
import pytest
from dual_review.joint import judge, windows_for
from dual_review import compare, save
from ui_demo.live_server import _scholar_id

ROOT=Path(__file__).resolve().parents[1]
BODY=[{'text':'We use F5-TTS as the backbone.', 'page':2},
      {'text':'We start from the official F5-TTS Base checkpoint.', 'page':3}]
TABLE='Table 2: Test results. WER ↓ SIM ↑ F5-TTS Base 2.45 0.72 OtherTTS 1.24 0.81'

def test_all_three_across_pages():
    x=judge('F5-TTS','-',BODY,[{'page':6,'text':TABLE}])
    assert x['after']==x['added']=='ABR'
    assert [e['page'] for e in x['evidence']]==[2,3,6]
    assert x['evidence'][2]['columns']==[('WER ↓','2.45'),('SIM ↑','0.72')]
    assert judge('F5-TTS','-',BODY,include_tables=False)['after']=='AR'


@pytest.mark.parametrize('text',[
  'F5-TTS is a training system. We used it in version 1.07 for 2.00 hours.',
  'Table 1: WER ↓ SIM ↑ OtherTTS 2.23 0.11 Another 2.12 0.87',
  'Table 1: WER ↓ SIM ↑ F5-TTS OtherTTS 2.23 0.11 Another 2.12 0.87',
  'Table 1: WER ↓ SIM ↑ F5-TTS 2.23 0.11',
  'Table 1: Ablation WER ↓ SIM ↑ F5-TTS 2.23 0.11 Another 2.12 0.87',
  'References [1] '+TABLE,
  'Table 1: WER ↓ SIM ↑ F5-TTS-XL 2.23 0.11 Another 2.12 0.87',
  'Table 1: Inventory F5-TTS 2.23 0.11 Another 2.12 0.87',
])
def test_reject_weak_tables(text):
    assert judge('F5-TTS','AR',BODY,[dict(text=text)])['added']=='-'


def test_negative_blocks_addition():
    j=judge('F5-TTS','A',[dict(text='We did not compare against F5-TTS.')],[dict(text=TABLE)])
    assert j['after']=='A' and j['status']=='conflict' and j['tables']==1


def test_missing_or_wrong_source():
    assert judge('F5-TTS','R',BODY,[dict(text=TABLE)],located=False)['status']=='insufficient'
    assert judge('F5-TTS','-',[],[dict(text=TABLE)])['status']=='insufficient'
    assert judge('F5-TTS','-',[dict(text='We use another model.')],[dict(text=TABLE)])['after']=='-'
    assert windows_for({'work_key':'LGESQL','citing_ref':{'arxiv':'2604.21164'}}) is None
    assert _scholar_id('Kai Yu')=='kaiyu' and not _scholar_id('other')


def test_same_models_still_send_joint_addition_to_review(tmp_path):
    row=dict(evidence_id='F001',work_key='F5-TTS',quotes=BODY[:1],
             citing_ref={'arxiv':'2604.21164v1'},llm_mode='llm',
             text_status='fulltext_located',primary_impact_type='method_adoption',polarity='positive')
    data=compare('kaiyu',[row],cache={},worker=lambda _: [[.9,.1,.1]])
    d=data['rows'][0]
    assert d['state']=='agree' and d['cls']=='A' and d['joint']['after']=='AB'
    assert row['needs_review'] and row['polarity']=='positive'
    save(tmp_path,data)
    assert len(json.loads((tmp_path/'joint_review.json').read_text(encoding='utf8')))==1


def test_coverage_and_provenance():
    d=json.loads((ROOT/'joint_data/review.json').read_text(encoding='utf8'))
    assert len(d['rows'])==len({r['key'] for r in d['rows']})==206
    assert sorted([sum(r['fold']==n for r in d['rows']) for n in range(1,6)])==[41]*4+[42]
    for r in d['rows']:
        assert set(r['baseline'].strip('-'))<=set(r['after'].strip('-'))
        assert set(r['joint']['added'].strip('-'))<={e['label'] for e in r['joint']['evidence']}
    magic=next(r for r in d['rows'] if r['arxiv']=='2604.21164')
    assert magic['joint']['after']=='ABR' and magic['joint']['evidence'][-1]['page']==7
