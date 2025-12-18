#!/usr/bin/env python3

import sys
import re
import os.path
import os
import time
import json
import pymssql
import mysql.connector
import decimal
from decimal import Decimal

USER = "alib_V80ZKECKAO2N"
PASSWORD = "941GKIIBH5AyGTza"


def decimalToDouble(dec):
    return float(dec)


def downloadLibrary(__DB, USER, PASSWORD, DATABASE):
    print("Downloading database", DATABASE, "to", __DB)

    conn = pymssql.connect("db.altiumlibrary.com", USER, PASSWORD, DATABASE)
    cur = conn.cursor(as_dict=True)

    cur.execute("SELECT * FROM information_schema.TABLES")
    tables = list(cur)
    cur.execute("SELECT * FROM information_schema.COLUMNS")
    cols = list(cur)

    try:
        os.remove(__DB)
    except:
        pass

    # sqconn = sqlite3.connect(__DB)
    sqconn = mysql.connector.connect(
        host="localhost", user="root", password="rugrats2003@2286", database=__DB
    )
    sqcur = sqconn.cursor()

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
            s += "(" + str(c["CHARACTER_MAXIMUM_LENGTH"]) + ")"
        elif s == "MONEY":
            s += "(" + str(c["NUMERIC_PRECISION"]) + "," + str(c["NUMERIC_SCALE"]) + ")"
        if s == "INT":
            return "INTEGER"
        if s == "VARBINARY":
            return "VARBINARY(100)"
        return s

    for tn in sorted(tab.keys()):
        if tn.startswith("z_"):  # Do not create real tables, only views
            continue

        t = tab[tn]
        cs = [f'CREATE TABLE IF NOT EXISTS `{t["TABLE_NAME"]}` (\n    ']

        for c in t["icols"]:
            if len(cs) > 1:
                cs.append(",\n    ")
            cs.append(f'`{c["COLUMN_NAME"]}` {typeconv(c)}')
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

        cs.append(")")
        cs = "".join(cs)
        try:
            sqcur.execute(cs)
        except:
            print("Error in:", cs)
            raise

    sqconn.commit()

    for tn in sorted(tab.keys()):
        if tn.startswith("z_"):  # Do not create real tables, only views
            continue

        print("Downloading", tn)
        cur.execute(f'SELECT * FROM "{tn}"')
        ctr = 0
        for r in cur:
            qry = ["REPLACE INTO `" + tn + "` (`"]
            k = sorted(r.keys())
            qry.append("`,`".join(k))
            qry.append("`) VALUES (")
            qry.append(",".join(["%s"] * len(k)))
            v = [r[ik] for ik in k]
            qry.append(")")

            qry = "".join(qry)
            try:
                sqcur.execute(qry, v)
            except:
                print("Error in:", qry)
                print(v)
                raise

            ctr += 1
            if (ctr % 50) == 0:
                sqconn.commit()

        sqconn.commit()

    print("Done.")


downloadLibrary("altium_library", USER, PASSWORD, "altium_library")
# downloadLibrary('Celestial_legacy.sqlite', USER, PASSWORD, 'altium_legacy')

try:
    with open("Altium Database Library V2.DbLib", "rb") as f:
        tpl = f.read().decode("latin-1")

    tpl = re.sub(
        r"^ConnectionString=.*$",
        "ConnectionString=DSN=Altium Lib;DESCRIPTION=Altium Lib;SERVER=localhost;UID=root;PWD={rugrats2003@2286};DATABASE=altium_library;PORT=3306",
        tpl,
        flags=re.M,
    )

    with open("Altium Database Library V2.DbLib", "wb") as f:
        f.write(tpl.encode("latin-1"))
        tpl = None
        print("Done")
except Exception as e:
    print(e)

"""
try:
    with open('Celestial Library Database.DbLib', 'rb') as f:
        tpl = f.read().decode('latin-1')

    tpl = re.sub(
        r'^ConnectionString=.*$',
        'ConnectionString=DSN=SQLite3 Datasource;Database=' +
        os.path.join(os.getcwd(), 'Celestial_legacy.sqlite').replace(
            '\\', '/'),
        tpl, flags=re.M)

    with open('Celestial Library Database Local.DbLib', 'wb') as f:
        f.write(tpl.encode('latin-1'))
        tpl = None
except:
    pass
"""


def patchLib(__DB):
    print(f"Resolving footprints/symbols in {__DB}...")
    # Legacy library patching
    footprints = {}
    symbols = {}
    footprintfile = {}
    symbolfile = {}

    # sqconn = sqlite3.connect(__DB)
    sqconn = mysql.connector.connect(
        host="localhost", user="root", password="rugrats2003@2286", database=__DB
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

    sqcur.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='altium_library'"
    )

    tables = list(sqcur.fetchall())

    # print(tables)

    sqlcmds = []
    for (tab,) in tables:
        print("Selecting from", tab)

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

        for row in sqcur.execute(
            f"SELECT `{Footprint_Ref}`, `{Footprint_Path}`, `{Library_Ref}`, `{Library_Path}`, `PartId` FROM `{tab}`"
        ):
            err = False
            fpr, fpp, lr, lp, partid = row

            if fpr not in footprints and fpr.upper() in footprints:
                fpr = footprints[fpr.upper()][0]

            if fpr not in footprints:
                print(f"Warning: table {tab}, footprint not found {fpr}")
                err = True

            if lr not in symbols and lr.upper() in symbols:
                lr = symbols[fpr.upper()][0]

            if lr not in symbols:
                print(f"Warning: table: {tab}, symbol not found: {lr}")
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
                        f"UPDATE `{tab}` SET `{Footprint_Ref}`=?, `{Footprint_Path}`=?, `{Library_Ref}`=?, `{Library_Path}`=? WHERE `PartId`=?",
                        (fpr, fpp, lr, lp, partid),
                    )
                )

    ctr = 0
    for cmd, params in sqlcmds:
        sqcur.execute(cmd, params)
        ctr += 1
        if ctr % 50 == 0:
            sqconn.commit()
    sqconn.commit()
    print("Done")


# patchLib("altium_library")
