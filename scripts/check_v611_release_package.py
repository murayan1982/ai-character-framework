"""Validate a v6.1.1 ZIP without executing files in it."""
import io
import zipfile

import build_v611_release_package as build

def verify(raw, side, name, expected):
    check=build.require
    check(len(raw)<=build.MAX_TOTAL and side==build.sidecar(raw,name),"archive or sidecar")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist()
        check(not z.comment and [i.filename for i in entries]==sorted(expected),"archive membership")
        for i in entries:
            build.validate_name(i.filename)
            check(i.orig_filename==i.filename and not i.is_dir() and not i.extra and not i.comment,"entry metadata")
            check(i.create_system==3 and i.external_attr==build.MODE<<16 and i.date_time==build.STAMP
                  and i.compress_type==zipfile.ZIP_DEFLATED and not i.flag_bits&1,"entry policy")
            check(i.file_size==len(expected[i.filename]) and i.file_size<=build.MAX_RATIO*max(1,i.compress_size),"size")
            with z.open(i) as fp:
                check(fp.read(i.file_size+1)==expected[i.filename],"source mismatch")
        check(z.testzip() is None,"CRC")
    check(build.pack(expected)==raw,"noncanonical archive")
    return {"bytes":len(raw),"entries":len(entries),"sha256":build.sha(raw)}

def main():
    args=build.arguments()
    data,_=build.load(args)
    raw=build.read_file(args.archive,build.MAX_TOTAL)
    side=build.read_file(args.archive.with_name(args.archive.name+".sha256"))
    print(verify(raw,side,args.archive.name,data))

if __name__=="__main__":
    main()
