"""Deterministic generator for packages/contracts/seeds/** artifacts."""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path

import truepnl_contracts as c
from truepnl_contracts.seed_bars import build_all_market_bars
from truepnl_contracts.seed_fixtures import build_all_parser_fixtures


def _ist_to_epoch_sec(ts_ist: str) -> int:
    dt = datetime.fromisoformat(ts_ist)
    return int(dt.timestamp())


def make_event(
    channel_id: str,
    telegram_msg_id: int,
    event_type: c.MessageEventType,
    ts_ist: str,
    *,
    raw_text: str | None = None,
    edit_ts_ist: str | None = None,
    pts: int | None = None,
    reply_to_msg_id: int | None = None,
    noforwards: bool = True,
    is_forwarded: bool = False,
    forward_from_channel_id: str | None = None,
    forward_from_msg_id: int | None = None,
    media_type: c.MediaType = "NONE",
    sticker_emoji: str | None = None,
) -> c.RawTelegramEvent:
    sec = _ist_to_epoch_sec(ts_ist)
    edit_sec = _ist_to_epoch_sec(edit_ts_ist) if edit_ts_ist is not None else None
    t_date = sec if event_type in ("MESSAGE_CREATED", "MESSAGE_EDITED") else None
    fwd_date = (sec - 120) if is_forwarded else None
    media_hash = (
        hashlib.sha256(f"{channel_id}:{telegram_msg_id}:{media_type}".encode("utf-8")).hexdigest()
        if media_type in ("PHOTO", "VOICE", "VIDEO_NOTE", "STICKER")
        else None
    )
    eid = c.build_event_id(
        telegram_msg_id,
        event_type,
        telegram_edit_date=edit_sec,
        pts=pts,
        observed_utc_sec=sec,
        raw_text=raw_text,
    )
    return c.RawTelegramEvent(
        channel_id=channel_id,
        event_id=eid,
        telegram_msg_id=telegram_msg_id,
        event_type=event_type,
        server_ingested_at_ist=ts_ist,
        server_ingested_at_ms=sec * 1000,
        telegram_date=t_date,
        telegram_edit_date=edit_sec,
        pts=pts,
        verification_tier="LIVE_STREAM_VERIFIED",
        ingestion_tier="TIER_A_PUBLIC_POOL",
        noforwards=noforwards,
        is_forwarded=is_forwarded,
        forward_date=fwd_date,
        forward_from_channel_id=forward_from_channel_id,
        forward_from_msg_id=forward_from_msg_id,
        reply_to_msg_id=reply_to_msg_id,
        media_type=media_type,
        sticker_emoji=sticker_emoji,
        media_sha256=media_hash,
        raw_text=raw_text,
    )


def build_sebi_registry() -> list[c.SebiRegistryEntry]:
    return [
        c.SebiRegistryEntry(
            reg_no="INH000008421",
            legal_entity_name="Alpha Quant Research Services Pvt. Ltd.",
            category="RA",
            valid_upi_handle="alphadesk.ra@validhdfc",
            aliases=["Alpha Quant Index Desk"],
        ),
        c.SebiRegistryEntry(
            reg_no="INH100001849",
            legal_entity_name="SMC Global Securities Ltd.",
            category="RA",
            valid_upi_handle="smcglobal.ra@validhdfc",
            aliases=["SMC Global Official"],
        ),
        c.SebiRegistryEntry(
            reg_no="INH000000412",
            legal_entity_name="Motilal Oswal Financial Services Ltd.",
            category="RA",
            valid_upi_handle="motilaloswal.ra@validicici",
            aliases=["Motilal Oswal - Official"],
        ),
        c.SebiRegistryEntry(
            reg_no="INH000013457",
            legal_entity_name="Registered Research Analyst Entity",
            category="RA",
            valid_upi_handle="registered.ra@validhdfc",
            aliases=[],
        ),
    ]


def build_seed_channels() -> dict[str, c.SeedChannelBundle]:
    c1 = "tg_1987654321"
    c1_events = [
        make_event(
            c1, 0, "CHANNEL_BIO_UPDATED", "2026-01-10T09:00:00+05:30",
            raw_text=(
                "SEBI Reg RA INH000099999 | VIP Access: https://superprofile.bio/niftyking | "
                "Fee UPI: kingtips@okaxis | Dhan Partner: https://dhan.co/invite/jackpot"
            ),
        ),
        make_event(
            c1, 1001, "MESSAGE_CREATED", "2026-02-11T14:20:00+05:30",
            raw_text="BTST BUY NIFTY 17FEB 24200 CE CMP 100 SL 88 TGT 145", pts=101,
        ),
        make_event(
            c1, 1002, "MESSAGE_CREATED", "2026-03-13T10:30:00+05:30",
            raw_text="POSITIONAL BUY NIFTY 17MAR 24800 CE CMP 100 TGT 185 HOLD TILL EXPIRY", pts=102,
        ),
        make_event(
            c1, 1003, "MESSAGE_CREATED", "2026-03-13T11:04:00+05:30",
            raw_text="AVERAGE MORE 1 LOT IN NIFTY 24800 CE AT CMP 72 NO SL ROCKET SOON",
            reply_to_msg_id=1002, pts=103,
        ),
        make_event(
            c1, 1004, "MESSAGE_CREATED", "2026-03-18T09:40:00+05:30",
            raw_text="BUY BANKNIFTY THIS WEEK 51500 CE CMP 210 SL 170 TGT 290", pts=104,
        ),
        make_event(
            c1, 1005, "MESSAGE_CREATED", "2026-03-19T10:00:00+05:30",
            raw_text="BUY NIFTY 24MAR 24400 PE CMP 90 SL 58 TGT 150", pts=105,
        ),
        make_event(
            c1, 1006, "MESSAGE_CREATED", "2026-03-19T10:20:00+05:30",
            raw_text="SAFE TRADERS BOOK 50% AT 96 RISKY TRADERS HOLD FOR 150 WITH SL 58",
            reply_to_msg_id=1005, pts=106,
        ),
        make_event(
            c1, 1005, "MESSAGE_EDITED", "2026-03-19T10:00:00+05:30",
            edit_ts_ist="2026-03-19T14:10:00+05:30",
            raw_text="BUY NIFTY 24MAR 24400 PE CMP 90 TGT 150 ALL TARGETS DONE", pts=107,
        ),
        make_event(c1, 1005, "MESSAGE_DELETED", "2026-03-19T15:20:00+05:30", pts=108),
        make_event(
            c1, 1007, "MESSAGE_CREATED", "2026-03-24T13:30:00+05:30",
            raw_text="HERO ZERO EXPIRY JACKPOT BUY NIFTY 24MAR 24700 CE CMP 40 SL 18 TGT 90", pts=109,
        ),
        make_event(
            c1, 1007, "MESSAGE_EDITED", "2026-03-24T13:30:00+05:30",
            edit_ts_ist="2026-03-24T15:00:00+05:30",
            raw_text="HERO ZERO EXPIRY JACKPOT BUY NIFTY 24MAR 24700 CE CMP 40 TGT 90 BOOKED", pts=110,
        ),
        make_event(c1, 1007, "MESSAGE_DELETED", "2026-03-24T15:22:00+05:30", pts=111),
        make_event(
            c1, 1008, "MESSAGE_CREATED", "2026-03-25T10:30:00+05:30",
            raw_text="BUY NIFTY 31MAR 26200 CE CMP 18 SL 10 TGT 35", pts=112,
        ),
        make_event(
            c1, 1009, "MESSAGE_CREATED", "2026-03-27T11:10:00+05:30",
            raw_text="BUY HDFCBANK 31MAR 1700 CE CMP 22 SL 12 TGT 40 POSITIONAL", pts=113,
        ),
        make_event(
            c1, 1010, "MESSAGE_CREATED", "2026-03-31T10:15:00+05:30",
            raw_text="BUY NIFTY 31MAR 24500 CE CMP 140 SL 115 TGT 148", pts=114,
        ),
        make_event(
            c1, 1011, "MESSAGE_CREATED", "2026-04-01T09:45:00+05:30",
            raw_text="NIFTY 25300 ce Buy above 115 TARGET: paid SL: paid", pts=115,
        ),
        make_event(
            c1, 1012, "MESSAGE_CREATED", "2026-04-01T10:00:00+05:30",
            raw_text="BUY NIFTY 07APR 25100 CE CMP 99 SL 75 TGT 135", pts=116,
        ),
        make_event(
            c1, 1013, "MESSAGE_CREATED", "2026-04-02T10:05:00+05:30",
            raw_text="SENSEX 82800 CE ABOVE - 400 TRG - 420/450/470+++ SL - PIAD WAIT FOR LEVEL", pts=117,
        ),
        make_event(
            c1, 1014, "MESSAGE_CREATED", "2026-04-02T12:00:00+05:30",
            raw_text=(
                "JOIN VIP SURE SHOT ROOM https://superprofile.bio/niftyking | "
                "PAY FEE TO kingtips@okaxis | FREE VIP ON DHAN https://dhan.co/invite/jackpot"
            ),
            pts=118,
        ),
        # 2 Disqualified Split-Group Forwards
        make_event(
            c1, 1015, "MESSAGE_CREATED", "2026-04-02T14:10:00+05:30",
            raw_text="BUY NIFTY 07APR 24500 CE CMP 120 TGT 180",
            is_forwarded=True, forward_from_channel_id="tg_1555000111", forward_from_msg_id=401, pts=119,
        ),
        make_event(
            c1, 1016, "MESSAGE_CREATED", "2026-04-03T14:15:00+05:30",
            raw_text="BUY NIFTY 07APR 24600 CE CMP 130 TGT 195",
            is_forwarded=True, forward_from_channel_id="tg_1555000222", forward_from_msg_id=502, pts=120,
        ),
        # Unparsed Non-Text Media (>20% rate: 4 photos + 2 voice notes = 6 vs 10 executable = 37.5%) + 1 sticker
        make_event(c1, 1017, "MESSAGE_CREATED", "2026-04-03T10:05:00+05:30", media_type="PHOTO", pts=121),
        make_event(c1, 1018, "MESSAGE_CREATED", "2026-04-03T10:35:00+05:30", media_type="PHOTO", pts=122),
        make_event(c1, 1019, "MESSAGE_CREATED", "2026-04-03T11:05:00+05:30", media_type="PHOTO", pts=123),
        make_event(c1, 1020, "MESSAGE_CREATED", "2026-04-03T11:35:00+05:30", media_type="PHOTO", pts=124),
        make_event(c1, 1021, "MESSAGE_CREATED", "2026-04-03T12:05:00+05:30", media_type="VOICE", pts=125),
        make_event(c1, 1022, "MESSAGE_CREATED", "2026-04-03T12:35:00+05:30", media_type="VOICE", pts=126),
        make_event(
            c1, 1023, "MESSAGE_CREATED", "2026-04-03T15:05:00+05:30",
            media_type="STICKER", sticker_emoji="🚀", pts=127,
        ),
    ]

    c2 = "tg_1845120987"
    c2_events = [
        make_event(
            c2, 0, "CHANNEL_BIO_UPDATED", "2026-01-08T09:00:00+05:30",
            noforwards=False,
            raw_text=(
                "Alpha Quant Research Services Pvt. Ltd. | SEBI Reg RA: INH000008421 | "
                "Verified Fee UPI: alphadesk.ra@validhdfc"
            ),
        ),
        make_event(
            c2, 2001, "MESSAGE_CREATED", "2026-01-20T09:45:00+05:30", noforwards=False,
            raw_text="RA DESK: BUY NIFTY 27JAN 23800 CE CMP 118 SL 96 TGT 158 INTRADAY", pts=201,
        ),
        make_event(
            c2, 2002, "MESSAGE_CREATED", "2026-02-05T10:05:00+05:30", noforwards=False,
            raw_text="RA DESK: BUY SENSEX 12FEB 78600 PE CMP 225 SL 202 TGT 280 INTRADAY", pts=202,
        ),
        make_event(
            c2, 2003, "MESSAGE_CREATED", "2026-02-19T10:10:00+05:30", noforwards=False,
            raw_text="RA DESK: BUY BANKNIFTY 31MAR 51500 CE CMP 310 SL 265 TGT 395 INTRADAY", pts=203,
        ),
        make_event(
            c2, 2004, "MESSAGE_CREATED", "2026-03-05T09:55:00+05:30", noforwards=False,
            raw_text="RA DESK: BUY RELIANCE 31MAR 1300 CE CMP 28 SL 21 TGT 38 INTRADAY", pts=204,
        ),
        make_event(
            c2, 2005, "MESSAGE_CREATED", "2026-03-18T10:20:00+05:30", noforwards=False,
            raw_text="RA DESK: BUY NIFTY 24MAR 24300 PE CMP 135 SL 118 TGT 175 INTRADAY", pts=205,
        ),
        make_event(
            c2, 2006, "MESSAGE_CREATED", "2026-04-02T09:45:00+05:30", noforwards=False,
            raw_text="RA DESK: BUY SENSEX 09APR 79200 CE CMP 240 SL 198 TGT 330 INTRADAY", pts=206,
        ),
    ]

    c3 = "tg_1770043210"
    c3_events = [
        make_event(
            c3, 0, "CHANNEL_BIO_UPDATED", "2026-03-20T09:00:00+05:30",
            raw_text="Institutional QIB Block Pool | Primary Market & Block Allocation Desk",
        ),
        make_event(
            c3, 3001, "MESSAGE_CREATED", "2026-04-01T09:32:00+05:30",
            raw_text=(
                "【Bulk trading close position notification】 Stock Name: HEROMOTORS "
                "Sell Price: About 101 Profit Rate: About 5% Sell time: 9:30-10:00"
            ),
            pts=301,
        ),
        make_event(
            c3, 3002, "MESSAGE_CREATED", "2026-04-02T09:10:00+05:30",
            raw_text=(
                "Install Kotak_Inst_DMA_v4.apk for Institutional QIB block quota and send "
                "margin deposit to qibpool@ybl."
            ),
            pts=302,
        ),
        make_event(
            c3, 3003, "MESSAGE_CREATED", "2026-04-02T10:15:00+05:30",
            raw_text="BUY NIFTY 07APR 24400 CE CMP 125 SL 105 TGT 160", pts=303,
        ),
        make_event(
            c3, 3004, "MESSAGE_CREATED", "2026-04-02T11:00:00+05:30",
            raw_text="FOR BEST ACCOUNT HANDLING SERVICE DM - https://wa.me/919000000000", pts=304,
        ),
        make_event(
            c3, 3005, "MESSAGE_CREATED", "2026-04-06T11:20:00+05:30",
            raw_text="BUY NIFTY 07APR 24600 CE CMP 132 SL 108 TGT 165", pts=305,
        ),
    ]

    c4 = "tg_1600000001"
    c4_events = [
        make_event(
            c4, 0, "CHANNEL_BIO_UPDATED", "2026-04-06T11:00:00+05:30",
            raw_text="Newly Linked VIP Room | Scoped read-only archive initialized.",
        ),
    ]

    return {
        c1: c.SeedChannelBundle(channel_id=c1, title="Nifty Jackpot King VIP", handle="@nifty_jackpot_king_vip", noforwards_default=True, events=c1_events),
        c2: c.SeedChannelBundle(channel_id=c2, title="Alpha Quant Index Desk", handle="@alpha_quant_ra_desk", noforwards_default=False, events=c2_events),
        c3: c.SeedChannelBundle(channel_id=c3, title="Institutional QIB Block Pool", handle="@inst_qib_block_pool", noforwards_default=True, events=c3_events),
        c4: c.SeedChannelBundle(channel_id=c4, title="Newly Linked VIP Room", handle=None, noforwards_default=True, events=c4_events),
    }


def write_all_seeds(seeds_dir: Path | None = None) -> None:
    out_dir = c.resolve_seeds_dir(seeds_dir)
    (out_dir / "channels").mkdir(parents=True, exist_ok=True)

    sebi_payload = [e.model_dump(mode="json") for e in build_sebi_registry()]
    (out_dir / "sebi_registry.json").write_text(json.dumps(sebi_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for cid, bundle in build_seed_channels().items():
        (out_dir / "channels" / f"{cid}.json").write_text(
            json.dumps(bundle.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    bars_payload = {
        k: [b.model_dump(mode="json") for b in v]
        for k, v in build_all_market_bars().items()
    }
    (out_dir / "market_bars.json").write_text(json.dumps(bars_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    fixtures_payload = [f.model_dump(mode="json") for f in build_all_parser_fixtures()]
    (out_dir / "parser_fixtures.json").write_text(json.dumps(fixtures_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    write_all_seeds()
    print("Generated canonical seeds in", c.resolve_seeds_dir())
