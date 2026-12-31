import argparse
import json
import sys
from pathlib import Path
from .core import ROOT, build, profile, read, save, price, write_csv
from .workbook import write_workbook

def main():
    parser=argparse.ArgumentParser(description='Alibaba review-first product collection toolkit')
    commands=parser.add_subparsers(dest='command',required=True)
    commands.add_parser('profiles')
    p=commands.add_parser('price');p.add_argument('--profile',required=True);p.add_argument('--amount',required=True);p.add_argument('--currency',choices=['USD','EUR'],required=True)
    p=commands.add_parser('browser-script');p.add_argument('--profile',required=True);p.add_argument('--output',required=True);p.add_argument('--target',action='append');p.add_argument('--include',help='JSON list of reviewed detail URLs; omit to collect catalogue only')
    p=commands.add_parser('build');p.add_argument('--profile',required=True);p.add_argument('--input',required=True);p.add_argument('--output-dir',required=True);p.add_argument('--template');p.add_argument('--allow-reviewed-template-change',action='store_true')
    p=commands.add_parser('images');p.add_argument('--profile',required=True);p.add_argument('--input',required=True);p.add_argument('--output-dir',required=True);p.add_argument('--prefix',required=True)
    args=parser.parse_args()
    if args.command=='profiles':
        print('\n'.join(p.stem for p in sorted((ROOT/'profiles').glob('*.json'))));return
    rules=profile(args.profile)
    if args.command=='price': print(json.dumps(price(args.amount,args.currency,rules)));return
    if args.command=='browser-script':
        targets=[{'url':x,'series':'CUSTOM'} for x in args.target] if args.target else rules['targets']
        config={'targets':targets,'adapter':rules['adapter'],'delayMs':2500,'maxPages':500,'include':read(args.include) if args.include else None}
        source=(ROOT/'browser/collect.js').read_text(encoding='utf8').replace('/*__CONFIG__*/null',json.dumps(config))
        Path(args.output).parent.mkdir(parents=True,exist_ok=True);Path(args.output).write_text(source,encoding='utf8')
        print('Generated browser script: '+args.output);return
    data=read(args.input);products=data['products'] if isinstance(data,dict) else data
    if args.command=='images':
        from .images import prepare_images
        save(Path(args.output_dir)/'image_manifest.local.json',prepare_images(products,rules,args.output_dir,args.prefix));print('Images prepared; publish only reviewed image bytes and sanitized provenance');return
    payload=build(products,rules);out=Path(args.output_dir);out.mkdir(parents=True,exist_ok=True)
    save(out/'upload_payload.json',payload);save(out/'complete_parameters.json',products)
    write_csv(out/'product_audit.csv',payload['audit']);write_csv(out/'pending.csv',payload['pending'])
    if args.template:
        report=write_workbook(args.template,out/'products_review.xlsx',payload,args.allow_reviewed_template_change);save(out/'verification.json',report)
    print(json.dumps({'rows':len(payload['rows']),'pending':len(payload['pending']),'workbook_created':bool(args.template)},ensure_ascii=False))

if __name__=='__main__':
    try: main()
    except (ValueError,KeyError,OSError) as e:
        print('ERROR: '+str(e),file=sys.stderr);sys.exit(2)
