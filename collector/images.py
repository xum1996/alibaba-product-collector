import hashlib
import io
import re
from pathlib import Path
from .core import gallery_images

def prepare_images(products, rules, directory, prefix):
    from PIL import Image, ImageOps
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./-]*',prefix) or '..' in prefix.split('/'):
        raise ValueError('Use a repository-relative image prefix')
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
    output=[]
    for p in products:
        sources=p.get('source_images',[])
        selected=gallery_images([x['source_url'] for x in sources],rules)
        by_url={x['source_url']:x for x in sources}
        for index,url in enumerate(selected,1):
            entry=by_url[url];content=Path(entry['source_file']).read_bytes()
            with Image.open(io.BytesIO(content)) as im:
                im=ImageOps.exif_transpose(im)
                rgba=im.convert('RGBA');base=Image.new('RGBA',rgba.size,'white');base.alpha_composite(rgba)
                resized=ImageOps.contain(base.convert('RGB'),(1254,1254),Image.Resampling.LANCZOS)
                canvas=Image.new('RGB',(1254,1254),'white');canvas.paste(resized,((1254-resized.width)//2,(1254-resized.height)//2))
                key=hashlib.sha256(content).hexdigest()[:24]
                path=directory/(key+'_1254.jpg');canvas.save(path,'JPEG',quality=95,subsampling=0)
            data=path.read_bytes()
            output.append({'model':p['model'],'position':index,'source_url':url,'source_sha256':hashlib.sha256(content).hexdigest(),
                           'file':str(path.resolve()),'repository_path':prefix.rstrip('/')+'/'+path.name,
                           'sha256':hashlib.sha256(data).hexdigest(),'git_sha':hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest(),
                           'width':1254,'height':1254})
    return output
