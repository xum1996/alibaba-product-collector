import csv
import hashlib
import json
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r'\b(?:Wholesale|Bulk Supply|High Quality|Best|Cheap|Wonderful)\b|[|"“”]', re.I)

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def save(path, data):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf8')

def profile(name):
    path = Path(name)
    if not path.is_file():
        if not re.fullmatch(r'[a-z0-9_-]+', name):
            raise ValueError('Use a profile name or an existing JSON file')
        path = ROOT/'profiles'/(name+'.json')
    return read(path)

def decimal(value):
    # Numeric source values must already have their locale and currency identified.
    if isinstance(value, bool) or not re.fullmatch(r'\d+(?:\.\d+)?', str(value)):
        raise ValueError('Price must be a plain positive decimal string, without currency or separators')
    result = Decimal(str(value))
    if not result.is_finite() or result <= 0:
        raise ValueError('Price must be finite and positive')
    return result

def price(source, currency, rules):
    amount = decimal(source)
    if currency not in ('USD', 'EUR'):
        raise ValueError('Only explicitly identified USD or EUR is supported')
    usd = amount * (decimal(rules['eur_usd']) if currency == 'EUR' else Decimal('1'))
    minimum = Decimal(str(rules.get('minimum_original_usd', 0)))
    if usd < minimum:
        raise ValueError('Original USD price is below the profile minimum')
    unit = int((usd * decimal(rules['discount_multiplier'])).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    if unit < 1:
        raise ValueError('Rounded selling price is zero')
    moq = next(t['quantity'] for t in rules['moq'] if t['max_usd'] is None or unit <= t['max_usd'])
    return {'source_usd': str(usd), 'unit_usd': unit, 'moq': moq}

def gallery_images(urls, rules):
    # Deduplicate only after applying the source-gallery index rule.
    mode = rules['images']['order']
    ordered = list(urls)
    if mode == 'last_to_first_then_take_up_to_6':
        ordered.reverse()
    elif mode == 'source_from_third_up_to_6_fallback_first_if_under_3':
        ordered = ordered[2:] if len(ordered) >= 3 else ordered
    elif mode not in ('first_original_gallery_image_only', 'source_order'):
        raise ValueError('Unknown gallery order: '+str(mode))
    return list(dict.fromkeys(ordered))[:rules['images']['max_per_product']]

def validate_record(p, rules):
    errors = []
    model = str(p.get('model', ''))
    short = str(p.get('short_model', model))
    title = str(p.get('title', ''))
    category = str(p.get('category', ''))
    if not model.strip() or model != model.strip() or '\n' in model:
        errors.append('Missing or invalid full model')
    if p.get('source_model') != model:
        errors.append('Full model must match the reviewed source model')
    if not short or len(short) >= 40:
        errors.append('Concise model must contain 1-39 characters')
    if not 90 <= len(title) <= 115:
        errors.append('Title must contain 90-115 characters including spaces')
    if not category or not title.startswith(model+' '+category+' '):
        errors.append('Title must start with continuous full model and category')
    remainder = title[len(model):] if title.startswith(model) else title
    if FORBIDDEN.search(title) or re.search(r'\b(\w+)\s+\1\b', remainder, re.I):
        errors.append('Forbidden punctuation, promotional phrase or repeated adjacent word')
    for brand in p.get('standalone_brands', []):
        if re.search(r'(?<!\w)'+re.escape(brand)+r'(?!\w)', remainder, re.I):
            errors.append('Standalone brand in title: '+brand)
    if rules.get('allowed_categories') and category not in rules['allowed_categories']:
        errors.append('Product category is outside this profile scope')
    for key in ('scope_reviewed', 'specifications_reviewed', 'gallery_order_verified', 'price_verified'):
        if p.get(key) is not True:
            errors.append('Review required: '+key)
    if not re.match(r'^https://', p.get('source_url', '')) or not p.get('captured_at'):
        errors.append('Source HTTPS URL and capture time are required')
    try:
        price(p.get('source_price'), p.get('currency'), rules)
    except (ValueError, InvalidOperation, KeyError, StopIteration) as e:
        errors.append(str(e))
    urls = p.get('image_urls', [])
    if not isinstance(urls, list):
        errors.append('image_urls must be an ordered list')
        urls = []
    if not urls and not rules['images']['allow_missing']:
        errors.append('Main image missing; obtain a reviewed same-series replacement')
    if len(urls) > rules['images']['max_per_product'] or len(set(urls)) != len(urls):
        errors.append('Too many or repeated output images')
    for url in urls:
        if not re.match(r'^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]{40}/.+', str(url)):
            errors.append('Output image must use an immutable GitHub raw commit URL')
    rep = p.get('image_replacement')
    if rep and (rep.get('series_match_verified') is not True or not all(rep.get(k) for k in ('reason','donor_model','source_url','original_url'))):
        errors.append('Replacement image requires same-series review and complete provenance')
    if not isinstance(p.get('attributes', {}), dict) or not isinstance(p.get('fields', {}), dict):
        errors.append('attributes and fields must be objects')
    return errors

def colnum(name):
    if not re.fullmatch('[A-Z]{1,3}', name):
        raise ValueError('Invalid column: '+str(name))
    result = 0
    for c in name:
        result = result*26+ord(c)-64
    return result

def colname(n):
    result = ''
    while n:
        n, r = divmod(n-1, 26)
        result = chr(65+r)+result
    return result

def build(records, rules):
    rows, audit, pending = [], [], []
    seen = set()
    mapping = rules['columns']
    for number, p in enumerate(records, 3):
        errors = validate_record(p, rules)
        if p.get('model') in seen:
            errors.append('Duplicate full model')
        seen.add(p.get('model'))
        if errors:
            raise ValueError(str(p.get('model'))+': '+'; '.join(errors))
        calculated = price(p['source_price'], p['currency'], rules)
        row = dict(rules.get('defaults', {}))
        # Only explicit, template-specific, reviewed fields are accepted.
        reserved = set(mapping.values()) | set(rules.get('image_columns', [])) | set(rules.get('blank_columns', []))
        start = colnum(rules['custom_start'])
        reserved |= {colname(n) for n in range(start, start+20)}
        for c, value in p.get('fields', {}).items():
            if c not in rules['reviewed_parameter_columns'] or c in reserved:
                raise ValueError('Unapproved parameter column '+c)
            if value is not None and value != '':
                row[c] = value
        values = {'title':p['title'], 'model':p['model'], 'mpn':p.get('mpn'), 'short_model':p.get('short_model',p['model']),
                  'brand':p.get('brand'), 'price':calculated['unit_usd'], 'moq':calculated['moq'],
                  'tier_quantity':calculated['moq'], 'tier_price':calculated['unit_usd'],
                  'unit':p.get('unit','Piece/Pieces')}
        for key, c in mapping.items():
            if values.get(key) is not None:
                row[c] = values[key]
        for c, url in zip(rules['image_columns'], p.get('image_urls', [])):
            row[c] = url
        for dst, src in rules.get('copy_columns', {}).items():
            if row.get(src):
                row[dst] = row[src]
        attributes = [(str(k),str(v)) for k,v in p.get('attributes',{}).items() if v is not None and str(v)]
        fitting = [(k,v) for k,v in attributes if len(k)<=40 and len(v)<=70]
        for i,(k,v) in enumerate(fitting[:10]):
            row[colname(start+2*i)] = k
            row[colname(start+2*i+1)] = v
        for k,v in attributes:
            if (k,v) not in fitting[:10]:
                pending.append({'model':p['model'],'field':k,'value':v,'reason':'Complete parameter retained outside 10 upload attribute pairs'})
        for c in rules.get('blank_columns', []):
            row.pop(c, None)
        if not p.get('image_urls'):
            pending.append({'model':p['model'],'field':'main_image','value':'','reason':'Missing image; retained according to profile'})
        for item in p.get('pending', []):
            pending.append({'model':p['model'],'field':item,'value':'','reason':'Supply or technical information to be confirmed'})
        rows.append(row)
        audit.append({'excel_row':number,'model':p['model'],'title':p['title'],'title_length':len(p['title']),
                      'source_url':p['source_url'],'captured_at':p['captured_at'],'source_price':p['source_price'],
                      'source_currency':p['currency'],**calculated,'image_urls':p.get('image_urls',[]),
                      'image_replacement':p.get('image_replacement')})
    if not rows:
        raise ValueError('No reviewed products supplied')
    return {'rows':rows,'audit':audit,'pending':pending,'column_count':rules['column_count'],
            'template_sha256':rules.get('template_sha256')}

def write_csv(path, rows):
    keys = list(dict.fromkeys(k for row in rows for k in row))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open('w', encoding='utf-8-sig', newline='') as f:
        out = csv.DictWriter(f, fieldnames=keys)
        out.writeheader()
        for row in rows:
            # Defuse spreadsheet formulas in source strings, retaining JSON originals.
            out.writerow({k: "'"+str(v) if isinstance(v,str) and v.startswith(('=','+','-','@')) else json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()})
