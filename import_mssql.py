#!/usr/bin/env python3

import sys
import re
import os.path
import os
import time
import json
import pymssql
import decimal

from decimal import Decimal
from datetime import datetime

# Edit with your altium-library credentials
USER = "alib_V80ZKECKAO2N"
PASSWORD = "941GKIIBH5AyGTza"

# Edit with your local server parameters
LocalDB = "altium_library"
LocalServer = "localhost"
LocalPort = "1434"
LocalUser = "altium"
LocalPass = "altium"


def downloadLibrary(__DB, USER, PASSWORD, DATABASE):
    print(
        "Getting database", DATABASE, "information schema to be used in", __DB, end=""
    )

    conn = pymssql.connect(server="db.altiumlibrary.com:80", port='1433', user=USER, password=PASSWORD, database=DATABASE)
    cur = conn.cursor(as_dict=True)

    cur.execute("SELECT * FROM information_schema.TABLES")
    tables = list(cur)
    cur.execute("SELECT * FROM information_schema.COLUMNS")
    cols = list(cur)

    try:
        os.remove(__DB)
    except:
        pass

    print(" ... OK")

    print("Connecting to local sql server", end="")
    sqconn = pymssql.connect(
        server=f"{LocalServer}:{LocalPort}",
        database=__DB,
        user=LocalUser,
        password=LocalPass,
    )
    sqcur = sqconn.cursor()
    print("  ... OK")

    sqcur.execute("SELECT * FROM information_schema.TABLES")
    __tables = list(sqcur)

    print(f"Droping all tables", end="")

    for __t in __tables:
        sqcur.execute(f"DROP TABLE [{__t[2]}]")

    print(f" ... OK")

    tab = {}

    for r in tables:
        r["cols"] = {}
        r["icols"] = []
        tab[r["TABLE_NAME"]] = r

    for c in cols:
        tn = c["TABLE_NAME"]
        if tn not in tab:
            continue
        t = tab[tn]
        cn = c["COLUMN_NAME"]
        t["cols"][cn] = c
        t["icols"].append(c)
        t["icols"].sort(key=lambda x: int(x["ORDINAL_POSITION"]))

    def typeconv(c):
        s = c["DATA_TYPE"]
        s = s.upper().strip()
        if s == "NVARCHAR":
            # print(c)
            # s += "(" + str(c["CHARACTER_MAXIMUM_LENGTH"]) + ")"
            s += "(" + str(255) + ")"
        elif s == "MONEY":
            s += "(" + str(c["NUMERIC_PRECISION"]) + "," + str(c["NUMERIC_SCALE"]) + ")"
        if s == "INT":
            return "INTEGER"
        return s

    print(f"Creating tables", end="")

    for tn in sorted(tab.keys()):
        if tn.startswith("z_"):  # Do not create real tables, only views
            continue

        t = tab[tn]

        cs = [
            f'IF NOT EXISTS (SELECT * FROM sys.objects \
            WHERE object_id = OBJECT_ID(N\'[{t["TABLE_NAME"]}]\') AND type in (N\'U\')) \
            BEGIN \
            CREATE TABLE "{t["TABLE_NAME"]}" (\n    '
        ]

        for c in t["icols"]:
            if len(cs) > 1:
                cs.append(",\n    ")
            cs.append(f'"{c["COLUMN_NAME"]}" {typeconv(c)}')
            if (
                c["IS_NULLABLE"] == "NO"
                and (c["ORDINAL_POSITION"] == 1 or c["COLUMN_NAME"].upper() == "PARTID")
                and c["DATA_TYPE"] == "int"
            ):
                cs.append(" PRIMARY KEY")
            if c["IS_NULLABLE"] == "NO":
                cs.append(" NOT NULL")
            if c["COLUMN_DEFAULT"] is not None:
                cs.append(f' DEFAULT "{c["COLUMN_DEFAULT"]}"')

        cs.append(" )\n\n")
        cs.append("END")
        cs = "".join(cs)
        try:
            sqcur.execute(cs)
        except:
            print("Error in:", cs)
            raise

    sqconn.commit()

    print(f" ... OK")

    for tn in sorted(tab.keys()):
        if tn.startswith("z_"):  # Do not create real tables, only views
            continue

        print("Downloading", tn)
        cur.execute(f'SELECT * FROM "{tn}"')
        ctr = 0
        for r in cur:
            qry = ['INSERT INTO "' + tn + '" ([']
            k = sorted(r.keys())
            qry.append("],[".join(k))
            qry.append("]) VALUES (")
            qry.append(",".join(["%s"] * len(k)))

            v = tuple([r[ik] for ik in k])

            qry.append(")")

            qry = "".join(qry)
            qry = qry.replace("None", "null")

            try:
                sqcur.execute(qry, v)
            except:
                print("Error in:", qry)
                # print(v)
                raise

            ctr += 1
            if (ctr % 50) == 0:
                sqconn.commit()

        sqconn.commit()


downloadLibrary(LocalDB, USER, PASSWORD, "altium_library")

try:
    with open("Altium Database Library V2.DbLib", "rb") as f:
        tpl = f.read().decode("latin-1")

    tpl = re.sub(
        r"^ConnectionString=.*$",
        f'ConnectionString = Provider=SQLNCLI11.1; User ID={LocalUser}; Password="{LocalPass}"; Initial Catalog={LocalDB}; Data Source="{LocalServer},{LocalPort}"; Initial File Name=""; Server SPN=""',
        tpl,
        flags=re.M,
    )

    with open("Altium Database Library V2 Local.DbLib", "wb") as f:
        f.write(tpl.encode("latin-1"))
        tpl = None
except:
    pass


def patchLib(__DB):
    print(f"Resolving footprints/symbols in {__DB}...")
    # Legacy library patching
    footprints = {}
    symbols = {}
    footprintfile = {}
    symbolfile = {}

    sqconn = pymssql.connect(
        server=f"{LocalServer}:{LocalPort}",
        database=__DB,
        user=LocalUser,
        password=LocalPass,
    )
    sqcur = sqconn.cursor()

    for dp, dd, ff in os.walk("footprints"):
        for fn in ff:
            fname = os.path.join(dp, fn)
            if not fname.upper().endswith(".PCBLIB"):
                continue

            with open(fname, "rb") as fh:
                data = fh.read().decode("latin-1")

            for r in re.finditer(r"PATTERN=([^|]+)\|", data, flags=re.M):
                if r.group(1) in footprints:
                    print("Warning: duplicate footprint found:", r.group(1))
                footprints[r.group(1)] = (r.group(1), fname)
                footprints[r.group(1).upper()] = (r.group(1), fname)
                footprintfile[fname] = True
                footprintfile[fname.upper()] = True

    for dp, dd, ff in os.walk("symbols"):
        for fn in ff:
            fname = os.path.join(dp, fn)
            if not fname.upper().endswith(".SCHLIB"):
                continue

            with open(fname, "rb") as fh:
                data = fh.read().decode("latin-1")

            for r in re.finditer(r"LIBREFERENCE=([^|]+)\|", data, flags=re.M):
                if r.group(1) in symbols:
                    print("Warning: duplicate footprint found:", r.group(1))
                symbols[r.group(1)] = (r.group(1), fname)
                symbols[r.group(1).upper()] = (r.group(1), fname)
                symbolfile[fname] = True
                symbolfile[fname.upper()] = True

            for r in re.finditer(r"LIBREF0=([^|]+)\|", data, flags=re.M):
                symbols[r.group(1)] = (r.group(1), fname)
                symbols[r.group(1).upper()] = (r.group(1), fname)

            for r in re.finditer(r"DESIGNITEMID=([^|]+)\|", data, flags=re.M):
                symbols[r.group(1)] = (r.group(1), fname)
                symbols[r.group(1).upper()] = (r.group(1), fname)

    sqcur.execute("SELECT * FROM information_schema.TABLES")
    tables = list(sqcur)

    sqlcmds = []
    for tab in tables:
        if tab == "DefaultMappings":
            continue

        Footprint_Ref = "Footprint Ref"
        Footprint_Path = "Footprint Path"
        Library_Ref = "Library Ref"
        Library_Path = "Library Path"

        if tab == "Components":
            Footprint_Ref = "FootprintRef"
            Footprint_Path = "FootprintPath"
            Library_Ref = "SymbolRef"
            Library_Path = "SymbolPath"

        try:
            r = sqcur.execute(
                f"SELECT [{Footprint_Ref}], [{Footprint_Path}], [{Library_Ref}], [{Library_Path}], [PartId] FROM [{tab[2]}]"
            )

            rows = list(sqcur)

            for row in rows:
                err = False
                fpr, fpp, lr, lp, partid = row

                if fpr not in footprints and fpr.upper() in footprints:
                    fpr = footprints[fpr.upper()][0]

                if fpr not in footprints:
                    # print(f"Warning: table {tab[2]}, footprint not found {fpr}")
                    err = True

                if lr not in symbols and lr.upper() in symbols:
                    lr = symbols[fpr.upper()][0]

                if lr not in symbols:
                    # print(f"Warning: table: {tab[2]}, symbol not found: {lr}")
                    err = True

                if err:
                    continue

                fpr = footprints[fpr][0]
                fpp = footprints[fpr][1]
                lr = symbols[lr][0]
                lp = symbols[lr][1]

                if fpr != row[0] or fpp != row[1] or lr != row[2] or lp != row[3]:
                    sqlcmds.append(
                        (
                            f"UPDATE [{tab[2]}] SET [{Footprint_Ref}]=%s, [{Footprint_Path}]=%s, [{Library_Ref}]=%s, [{Library_Path}]=%s WHERE [PartId]=%s",
                            (fpr, fpp, lr, lp, partid),
                        )
                    )
        except:
            pass

    ctr = 0
    for cmd, params in sqlcmds:
        sqcur.execute(cmd, params)
        ctr += 1
        if ctr % 50 == 0:
            sqconn.commit()
    sqconn.commit()
    print("Done", end="\r\n\r\n")


patchLib(LocalDB)
