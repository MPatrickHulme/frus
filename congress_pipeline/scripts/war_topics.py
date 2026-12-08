"""The seven CSUMF wars for the new-media war files (2026-12-08): windows, names and fields as in CR_wars_wide /
Quorum_wars_wide, plus two topic patterns per war.
  CTX  -- capitalised forms in the crisis parser's style (statements_hearings_parse.topic_regex), used for the
          context rule that selected our crisis turns (turn / near / title / sitting_dense). Michael chose this rule
          for the war files (Dec 8, 13:58 UTC).
  STRICT -- CSUMF's own war retrieval rule (codebook 2.3, build_war_corpus.py): case-insensitive, word-start prefixes
          (WWI german; WWII german, japan; Korea korea; Vietnam viet, indochin, cambodi, lao; Gulf iraq, kuwait,
          saddam, persian gulf; Afghanistan afghan, taliban; Iraq iraq). names_war = 1 when the statement itself
          matches, i.e. the CSUMF-style subset.
Afghanistan and Iraq use the Quorum_wars windows (Afghanistan to 2021-08-31), the only CSUMF files that cover the end
of the Afghanistan war."""
import re
import pandas as pd

WARS = {  # key: (crisis_name, start, end, us_force_init, era)
    'wwi':         ('World War I (1914-1918)',      '1914-01-01', '1918-11-11', '1917-04-06', 'pre1945'),
    'wwii':        ('World War II (1935-1945)',     '1935-01-01', '1945-09-02', '1941-12-07', 'pre1945'),
    'korea':       ('Korean War (1950-1953)',       '1950-01-05', '1953-08-03', '1950-06-30', 'postwar'),
    'vietnam':     ('Vietnam War (1954-1975)',      '1954-01-06', '1975-06-27', '1965-03-08', 'postwar'),
    'gulf':        ('Persian Gulf War (1990-1991)', '1990-01-23', '1991-11-27', '1991-01-17', 'postwar'),
    'afghanistan': ('Afghanistan War (2001-2021)',  '2001-01-22', '2021-08-31', '2001-10-07', 'postwar'),
    'iraq':        ('Iraq War (2002-2011)',         '2002-01-23', '2011-12-31', '2003-03-19', 'postwar'),
}
STRICT_TERMS = {'wwi': ['german'], 'wwii': ['german', 'japan'], 'korea': ['korea'],
                'vietnam': ['viet', 'indochin', 'cambodi', 'lao'], 'gulf': ['iraq', 'kuwait', 'saddam', 'persian gulf'],
                'afghanistan': ['afghan', 'taliban'], 'iraq': ['iraq']}
STRICT = {w: re.compile(r"\b(?:" + "|".join(t) + r")", re.I) for w, t in STRICT_TERMS.items()}
_VIET = r"Viet[\s.\-]*(?:[Nn]am|NAM|[Cc]ong|CONG|Minh|MINH)\w*|VIET[\s.\-]*NAM\w*|Vietnam\w*"
CTX_SRC = {
    'wwi': r"German\w*|GERMAN\w*",
    'wwii': r"German\w*|GERMAN\w*|Japan\w*|JAPAN\w*",
    'korea': r"Korea\w*|KOREA\w*",
    'vietnam': _VIET + r"|Indo-?[Cc]hin\w*|INDO-?CHIN\w*|Cambodi\w*|CAMBODI\w*|Lao(?:s|tian\w*)?\b|LAOS\b",
    'gulf': r"Iraq\w*|IRAQ\w*|Kuwait\w*|KUWAIT\w*|Saddam|SADDAM|Persian Gulf|PERSIAN GULF",
    'afghanistan': r"Afghan\w*|AFGHAN\w*|Taliban\w*|TALIBAN\w*",
    'iraq': r"Iraq\w*|IRAQ\w*",
}
CTX = {w: re.compile(r"\b(?:" + p + r")") for w, p in CTX_SRC.items()}


def wars_on(date):
    """Wars whose window holds the date (ISO string or Timestamp)."""
    d = pd.Timestamp(date)
    return [w for w, (_, a, b, _, _) in WARS.items() if pd.Timestamp(a) <= d <= pd.Timestamp(b)]


def wars_near(published, before_days=400, after_days=7):
    """Wars a hearing published on this date may cover (sittings run up to ~400 days before publication)."""
    d = pd.Timestamp(published)
    return [w for w, (_, a, b, _, _) in WARS.items()
            if pd.Timestamp(a) <= d + pd.Timedelta(days=after_days) and d - pd.Timedelta(days=before_days) <= pd.Timestamp(b)]


def war_fields(w, date):
    name, a, b, f, era = WARS[w]
    return dict(crisis_id='', crisis_name=name, era=era, period=str(date)[:4], start_date=a, end_date=b, us_force_init=f,
                crisis_status='during_crisis', combat_status='pre_combat' if str(date) < f else 'post_combat',
                us_escalation='', escalation_label='', us_deaths='', continuing_war='')
