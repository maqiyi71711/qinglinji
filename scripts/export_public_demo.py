"""Export approved on-sale course demos using a SQLite read-only connection."""
import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path, PurePosixPath
from PIL import Image, UnidentifiedImageError
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from qa_tests.demo_products import PRODUCTS
MAX_BYTES=5*1024*1024
MAX_PIXELS=20_000_000
PREFIX="【课程演示】"

def export(database,media,output):
    database=Path(database).resolve(strict=True)
    media=Path(media).resolve(strict=True)
    output=Path(output).resolve()
    if output in database.parents or output in media.parents or output==database or output==media:
        raise ValueError('导出目录不能覆盖数据库或媒体源目录。')
    output.mkdir(parents=True,exist_ok=True)
    assets=ROOT/'demo_assets'/'products'
    credits={x['file']:x for x in json.loads((ROOT/'demo_assets'/'manifest.json').read_text(encoding='utf-8'))}
    approved={s:(t,c,d) for s,t,c,p,d in PRODUCTS}
    result={'exported':0,'not_on_sale':0,'non_demo_owner':0,'replaced_user_photo':[],'skipped':[]}
    records=[]
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
            raise ValueError('只读数据库完整性检查失败。')
        users={r['id']:r['username'] for r in db.execute('SELECT id,username FROM auth_user')}
        query='SELECT d.key,p.seller_id,p.title,p.price,p.category,p.campus,p.description,p.status,p.image FROM market_demoproduct d JOIN market_product p ON p.id=d.product_id ORDER BY d.key'
        for row in db.execute(query):
            key=row['key']
            if key not in approved:
                result['skipped'].append({'key':key,'reason':'不在审核过的30件演示清单'}); continue
            if users.get(row['seller_id'])!='seller_demo':
                result['non_demo_owner']+=1; result['skipped'].append({'key':key,'reason':'演示卖家归属不匹配'}); continue
            if row['status']!='ON_SALE':
                result['not_on_sale']+=1; continue
            title,category,description=approved[key]
            # Use only text included with the reviewed demo catalog, never live freeform text.
            credit=credits.get(key+'.jpg')
            if not credit:
                result['skipped'].append({'key':key,'reason':'缺少图片许可记录'}); continue
            source=assets/(key+'.jpg')
            if hashlib.sha256(source.read_bytes()).hexdigest()!=credit['sha256']:
                raise ValueError('项目照片与许可清单摘要不符：'+key)
            live=(media/row['image']).resolve() if row['image'] else None
            if not live or not live.is_file() or media not in live.parents or hashlib.sha256(live.read_bytes()).hexdigest()!=credit['sha256']:
                result['replaced_user_photo'].append(key)
            if source.stat().st_size>MAX_BYTES:
                result['skipped'].append({'key':key,'reason':'审批照片超过商品上传限制'}); continue
            try:
                with Image.open(source) as im:
                    if im.format!='JPEG' or im.width*im.height>MAX_PIXELS: raise ValueError('照片格式/像素不符')
                    im.verify()
            except (OSError,UnidentifiedImageError,ValueError) as exc:
                result['skipped'].append({'key':key,'reason':str(exc)}); continue
            relative=PurePosixPath('images')/'products'/(key+'.jpg')
            destination=output.joinpath(*relative.parts)
            destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes(source.read_bytes())
            records.append({'key':key,'seller':'seller_demo','title':title,'price':str(row['price']),
                'category':category,'campus':'演示校区','description':description,'status':'ON_SALE',
                'image':relative.as_posix(),'image_sha256':credit['sha256'],'image_bytes':destination.stat().st_size,
                'credit':credit['credit'],'license':credit['license'],'source':credit['source']})
    records.sort(key=lambda item:item['key'])
    (output/'catalog.json').write_text(json.dumps({'schema':1,'seller':'seller_demo','buyer':'buyer_demo','products':records},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (output/'LICENSES.md').write_text('# 演示照片许可与署名\n\n照片逐张沿用来源原许可，代码许可不改变照片许可。\n\n'+'\n'.join(f"- `{item['image']}` — {item['credit']} · {item['license']} · {item['source']}" for item in records)+'\n',encoding='utf-8')
    result.update(exported=len(records),source_database_read_only=True)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database',required=True); parser.add_argument('--media',required=True); parser.add_argument('--output',required=True)
    print(json.dumps(export(**vars(parser.parse_args())),ensure_ascii=False,indent=2))
