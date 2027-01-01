r"""

 _______  _______         _______  _______  _______  _______  _______  _______  _______
(  ___  )(  ____ \       (  ____ \(  ____ \(  ____ )(  ___  )(  ____ )(  ____ \(  ____ )
| (   ) || (    \/       | (    \/| (    \/| (    )|| (   ) || (    )|| (    \/| (    )|
| |   | || (__     _____ | (_____ | |      | (____)|| (___) || (____)|| (__    | (____)|
| |   | ||  __)   (_____)(_____  )| |      |     __)|  ___  ||  _____)|  __)   |     __)
| |   | || (                   ) || |      | (\ (   | (   ) || (      | (      | (\ (
| (___) || )             /\____) || (____/\| ) \ \__| )   ( || )      | (____/\| ) \ \__
(_______)|/              \_______)(_______/|/   \__/|/     \||/       (_______/|/   \__/

"""

import logging
import os

import ofscraper.utils.me as me_util
from ofscraper.utils.cache.profile import is_profile_cached

log = logging.getLogger("shared")

# set, they decide whether the account's own media is skipped, whatever
# download_options.filter_self_media says
SELF_MEDIA_VARIABLES = ("FILTER_SELF_MEDIA", "OFSC_FILTER_SELF_MEDIA")


def self_media_variable():
    """The environment variable that decides, if one is set: (name, value)."""
    for name in SELF_MEDIA_VARIABLES:
        value = os.environ.get(name)
        if value is not None:
            return name, value
    return None


def skip_self_media():
    """Whether the run skips the media in messages the account sent."""
    import ofscraper.utils.config.data as config_data

    variable = self_media_variable()
    if variable:
        return variable[1].strip().lower() in ("true", "1")
    try:
        return config_data.get_filter_self_media()
    except Exception as e:
        # config.json can't be read (e.g. settings not set up): ofscraper's
        # default, which skips
        log.debug(f"filter_self_media: config not read ({e}), skipping own media")
        return True


def seperate_avatars(data):
    return list(filter(lambda x: seperate_avatar_helper(x) is False, data))


def seperate_avatar_helper(ele):
    return is_profile_cached(ele)


def seperate_by_self(data):
    my_id = me_util.get_id()
    if skip_self_media():
        return list(filter(lambda x: x.post.fromuser != my_id, data))
    return data
