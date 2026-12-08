"""T#59: Robert Way is missing from the analysts of GLIMS submission 589.

Submission 589 is region 04-09 (Labrador, 103 outlines), from Way et al. (2014).
The correction is in corrections/t059_submission_info.csv.
"""
from .. import config as cfg
from ..corrections import apply_side_table

ISSUE = 'T#59'
TITLE = 'Missing analyst in submission 589'
SECTION = 'values'
CHANGELOG = """
Robert Way was missing from the analysts of GLIMS submission 589 (region 04, subregion 04-09
Labrador, 103 outlines) in `submission_info.csv`. He is now listed.
"""

TABLE = cfg.CORRECTIONS_DIR / 't059_submission_info.csv'


def apply(build):
    apply_side_table(build, TABLE, 'submission_info.csv', key='subm_id')
