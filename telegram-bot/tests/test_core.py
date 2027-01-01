import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from core import (  # noqa: E402
    Choice,
    clock,
    decode_choice,
    default_choice,
    direct_file_name,
    error_label,
    extract_url,
    human_size,
    instagram_pictures,
    is_direct_file,
    is_public_host,
    is_public_http_url,
    media_cache_key,
    media_hosts,
    media_identity,
    load_settings,
    normalize_channel,
    offered_heights,
    parse_buttons,
    parse_spotify_track,
    profile_name,
    progress_text,
    redact,
    resolved_addresses_are_public,
    safe_filename,
    save_settings,
    source_of,
    spotify_kind,
    spotify_search_query,
    subtitle_track,
    twitter_pictures,
    video_format,
)


def test_url_is_found_without_trailing_punctuation():
    assert extract_url("look: https://youtu.be/abc123, nice") == "https://youtu.be/abc123"
    assert extract_url("(https://example.com/a?b=1)") == "https://example.com/a?b=1"
    assert extract_url("no link here") is None


def test_private_and_local_addresses_are_refused():
    for bad in (
        "http://localhost/x",
        "http://127.0.0.1/x",
        "http://10.0.0.5/x",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://printer.local/",
        "ftp://example.com/file",
        "file:///etc/passwd",
        "http://intranet/",
    ):
        assert not is_public_http_url(bad), bad
    assert is_public_http_url("https://www.instagram.com/reel/abc/")
    assert is_public_http_url("http://93.184.216.34/file.zip")


def test_a_name_resolving_inside_the_network_is_refused():
    assert resolved_addresses_are_public(["93.184.216.34"])
    assert not resolved_addresses_are_public(["93.184.216.34", "10.1.2.3"])
    assert not resolved_addresses_are_public([])


def test_spotify_links_are_recognised():
    assert spotify_kind("https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC?si=x") == "track"
    assert spotify_kind("https://open.spotify.com/intl-fa/album/abc") == "album"
    assert spotify_kind("https://youtube.com/watch?v=1") is None


def test_spotify_track_is_read_from_the_page():
    page = (
        '<meta property="og:title" content="Never Gonna Give You Up"/>'
        '<meta property="og:description" content="Rick Astley · Whenever You Need Somebody · Song · 1987"/>'
    )
    assert parse_spotify_track(page) == ("Never Gonna Give You Up", "Rick Astley")
    assert parse_spotify_track("<html></html>") is None
    assert spotify_search_query("Song", "Artist") == "ytsearch1:Artist Song audio"
    assert spotify_search_query("Song", "") == "ytsearch1:Song audio"


def test_choices_round_trip_and_bad_data_is_refused():
    data = Choice("video", 720).encode("tok")
    assert decode_choice(data) == (Choice("video", 720), "tok")
    assert decode_choice(Choice("audio").encode("t")) == (Choice("audio"), "t")
    assert decode_choice(Choice("gif").encode("t")) == (Choice("gif"), "t")
    assert decode_choice(Choice("subs").encode("t")) == (Choice("subs"), "t")
    assert len(data) < 64
    for bad in ("", "x:1:t", "v:abc:t", "v:1", "v:1:t:u"):
        assert decode_choice(bad) is None


def test_saved_default_is_used_only_when_the_link_offers_its_kind():
    video = [Choice("video", 1080), Choice("video", 360), Choice("audio")]
    assert default_choice("720", video) == Choice("video", 720)
    assert default_choice("best", video) == Choice("video")
    assert default_choice("audio", video) == Choice("audio")
    assert default_choice("720", [Choice("audio")]) is None  # a song: ask
    assert default_choice(None, video) is None
    assert default_choice("junk", video) is None


def test_only_heights_the_video_has_are_offered():
    assert offered_heights([360, 720, 1080]) == [1080, 720, 360]
    assert offered_heights([144, 240]) == [240, 144]
    assert offered_heights([1080, 2160, 1440, 720, 480, 360]) == [2160, 1440, 1080, 720]
    assert offered_heights([None]) == []
    assert offered_heights([540]) == [480]


def test_format_selector_caps_height():
    assert "height<=720" in video_format(720)
    assert video_format(None) == "bv*+ba/b"


def test_media_cache_key_uses_canonical_media_and_choice():
    info = {
        "extractor_key": "Youtube",
        "id": "abc123",
        "webpage_url": "https://youtube.com/watch?v=abc123",
    }
    identity = media_identity(info, "https://youtu.be/other")
    assert identity == "Youtube:abc123"
    assert media_cache_key(identity, Choice("video", 720)) == "Youtube:abc123|video:720"
    assert media_cache_key(identity, Choice("audio")) == "Youtube:abc123|audio:0"


def test_media_hosts_collects_page_and_format_hosts():
    info = {
        "webpage_url": "https://redirected.example/watch",
        "url": "https://cdn.example/a.mp4",
        "formats": [{"url": "https://cdn.example/b.mp4"}, {"manifest_url": "http://10.0.0.1/m.m3u8"}, {}],
        "requested_formats": [{"url": "https://[::1]/v.mp4"}],
    }
    assert media_hosts(info) == {"redirected.example", "cdn.example", "10.0.0.1", "::1"}
    assert media_hosts({}) == set()
    assert not all(is_public_host(h) for h in media_hosts(info))


def test_progress_text_shows_what_is_known():
    mb = 1024 * 1024
    assert progress_text(3 * mb, 10 * mb, mb, 7) == "▰▰▰▱▱▱▱▱▱▱ 30%\n3.0 MB / 10.0 MB · 1.0 MB/s · ⏱ 0:07"
    assert progress_text(3 * mb, 10.0 * mb, None, None).startswith("▰▰▰▱▱▱▱▱▱▱ 30%\n")  # HLS totals are floats
    assert progress_text(3 * mb, None, None, None) == "3.0 MB"
    assert progress_text(12 * mb, 10 * mb, None, None).startswith("▰" * 10 + " 100%")  # a wrong estimate
    assert clock(3725) == "1:02:05"


def test_helpers():
    assert human_size(512) == "512 B"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"
    assert safe_filename('a/b:c*?.mp4') == "a_b_c__.mp4"
    assert safe_filename("...") == "file"


def test_links_are_sorted_into_sources():
    assert source_of("https://www.youtube.com/watch?v=1") == "youtube"
    assert source_of("https://youtu.be/abc") == "youtube"
    assert source_of("https://x.com/a/status/1") == "twitter"
    assert source_of("https://open.spotify.com/track/1") == "spotify"
    assert source_of("https://notyoutube.com/v") == "other"


def test_channel_names_are_normalized():
    assert normalize_channel("@my_channel") == "@my_channel"
    assert normalize_channel("my_channel") == "@my_channel"
    assert normalize_channel("https://t.me/my_channel") == "@my_channel"
    for bad in ("", "@ab", "@1abc", "https://example.com/x", "@a b c"):
        assert normalize_channel(bad) is None, bad


def test_settings_survive_a_restart_and_bad_files_fall_back(tmp_path):
    path = str(tmp_path / "state.json")
    defaults = {"disabled_sources": [], "sponsors": [], "shorten": True, "paused": False}
    assert load_settings(path) == defaults
    save_settings(path, {"disabled_sources": ["tiktok"], "sponsors": ["@chan_one"], "shorten": False, "paused": True})
    assert load_settings(path) == {"disabled_sources": ["tiktok"], "sponsors": ["@chan_one"], "shorten": False, "paused": True}
    (tmp_path / "state.json").write_text('{"disabled_sources": ["nope"], "sponsors": ["bad name"]}')
    assert load_settings(path) == defaults
    (tmp_path / "state.json").write_text("not json")
    assert load_settings(path) == defaults


def test_secrets_are_redacted_from_log_text():
    token = "123456789:AAH" + "x" * 32
    assert token not in redact(f"POST https://api.telegram.org/bot{token}/getUpdates")
    assert redact("proxy socks5h://me:hunter2@host:1080 down") == "proxy socks5h://***@host:1080 down"
    assert redact("https://cdn.x/v.mp4?id=7&token=abc&Signature=def") == "https://cdn.x/v.mp4?id=7&token=***&Signature=***"
    assert redact("{'Cookie': 'sid=abc', 'X': 1}") == "{'Cookie': ***"
    assert redact("Authorization: Bearer abc") == "Authorization: ***"
    assert redact("GET https://xl.gl/api?api=aa23e0&url=x") == "GET https://xl.gl/api?api=***&url=x"
    plain = "https://x.com/amirreza_gif/status/2130262988502237295/video/1 resolves to 10.10.34.36"
    assert redact(plain) == plain


def test_broadcast_buttons_are_parsed_into_rows():
    assert parse_buttons("Site - https://a.example\n\nA - B - tg://resolve?domain=x | Ch - http://t.me/c") == [
        [("Site", "https://a.example")],
        [("A - B", "tg://resolve?domain=x"), ("Ch", "http://t.me/c")],
    ]
    assert parse_buttons("Ok - https://a.example\n\nno link here") == 3
    assert parse_buttons("Bad - javascript:alert(1)") == 1
    assert parse_buttons(" - https://a.example") == 1
    assert parse_buttons("   ") == 1


def test_pages_and_manifests_are_not_direct_files():
    assert not is_direct_file("text/html; charset=utf-8")
    assert not is_direct_file("application/vnd.apple.mpegURL")
    assert is_direct_file("application/zip")
    assert is_direct_file(None)


def test_direct_file_name_prefers_the_server_name():
    assert direct_file_name("https://a.com/dl?id=1", 'attachment; filename="report.pdf"') == "report.pdf"
    assert direct_file_name("https://a.com/x", "attachment; filename*=UTF-8''%D9%81.txt") == "\u0641.txt"
    assert direct_file_name("https://a.com/files/my%20doc.zip?x=1", None) == "my doc.zip"
    assert direct_file_name("https://a.com/", None) == "file"
    assert direct_file_name("https://a.com/x", 'attachment; filename="../../etc/passwd"') == "_.._etc_passwd"


def test_subtitle_track_prefers_user_language_then_written_subtitles():
    info = {
        "language": "de",
        "subtitles": {"live_chat": [], "de": [], "en-US": []},
        "automatic_captions": {"fa": [], "en": [], "de": []},
    }
    assert subtitle_track(info, "en-GB") == ("en-US", False)
    assert subtitle_track(info, "fa") == ("en-US", False)  # written English beats auto Persian
    assert subtitle_track({**info, "subtitles": {"de": []}}, "fa") == ("de", False)
    assert subtitle_track({**info, "subtitles": {}}, "fa") == ("fa", True)
    assert subtitle_track({"automatic_captions": {"de": []}, "language": "de"}, None) == ("de", True)
    assert subtitle_track({"subtitles": {"live_chat": []}}, "en") is None
    assert subtitle_track({}, "en") is None


def test_error_labels_group_failures_and_hide_what_was_asked_for():
    for error, expected in (
        ("\x1b[0;31mERROR:\x1b[0m [youtube] dQw4: Video unavailable; please report this issue on x", "[youtube] Video unavailable"),
        ("ERROR: [youtube:search] some artist song: HTTP Error 403: Forbidden", "[youtube:search] HTTP Error 403: Forbidden"),
        ("[generic] Unable to download webpage: timed out", "[generic] Unable to download webpage: timed out"),
        ("Unsupported URL: https://example.com/private?id=1", "Unsupported URL: <link>"),
        (OSError(28, "No space left on device", "/tmp/x/My video.mp4"), "[Errno 28] No space left on device: <path>"),
        (ValueError(), "ValueError"),
        ("first\nsecond", "first"),
    ):
        assert error_label(error) == expected
    assert "secret" not in error_label("failed at 12345678:secretsecretsecretsecretsecret1234")


def test_profile_links_are_told_from_posts_and_site_pages():
    for url, name in (
        ("https://x.com/nasa", "nasa"), ("https://twitter.com/NASA/?s=20", "NASA"), ("https://mobile.twitter.com/nasa", "nasa"),
        ("https://x.com/nasa/photo", "nasa"), ("https://x.com/nasa/header_photo", "nasa"),
        ("https://www.instagram.com/nat.geo_1/?igsh=abc", "nat.geo_1"), ("https://instagram.com/nasa#x", "nasa"),
        ("https://x.com/nasa/status/1", None), ("https://x.com/home", None), ("https://x.com/", None),
        ("https://www.instagram.com/p/abc/", None), ("https://www.instagram.com/reels/", None),
        ("https://www.instagram.com/nasa/reels/", None), ("https://www.instagram.com/stories/nasa/", None),
        ("https://help.x.com/en", None), ("https://notx.com/nasa", None), ("https://x.com.evil.example/nasa", None),
    ):
        assert profile_name(url) == name, url


def test_twitter_pictures_are_full_size_and_missing_ones_left_out():
    def answer(**user):
        return {"data": {"user_result_by_screen_name": {"result": user}}}

    avatar, banner = {"image_url": "https://pbs.twimg.com/profile_images/1/a_normal.jpg"}, {"image_url": "https://pbs.twimg.com/profile_banners/1/2"}
    full = "https://pbs.twimg.com/profile_images/1/a.jpg"
    assert twitter_pictures(answer(avatar=avatar, banner=banner)) == {"avatar": full, "banner": banner["image_url"]}
    assert twitter_pictures(answer(avatar=avatar, banner={})) == {"avatar": full}
    assert twitter_pictures(answer(__typename="UserUnavailable")) == twitter_pictures({"data": {}}) == {}


def test_instagram_picture_is_the_largest_of_the_right_account():
    page = (
        r'"viewer":{"profile_pic_url":"https:\/\/cdn.example\/me_n.jpg?stp=dst-jpg_s640x640_tt6&oh=0","username":"me"}'
        r'"user":{"id":"1","profile_pic_url":"https:\/\/cdn.example\/nasa_n.jpg?stp=dst-jpg_s150x150_tt6&efg=a\u00253D&oh=1","username":"nasa"}'
        '<img src="https://cdn.example/nasa_n.jpg?stp=dst-jpg_s240x240_tt6&amp;efg=a%3D&amp;oh=2" />'
    )
    assert instagram_pictures(page, "NASA") == {"avatar": "https://cdn.example/nasa_n.jpg?stp=dst-jpg_s240x240_tt6&efg=a%3D&oh=2"}
    small = page.split("<img")[0]
    assert instagram_pictures(small, "nasa") == {"avatar": "https://cdn.example/nasa_n.jpg?stp=dst-jpg_s150x150_tt6&efg=a%3D&oh=1"}
    assert instagram_pictures(page, "nas") == {}
