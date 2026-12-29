"""The SRP maths and secret hash, tested directly (spec 0001, Testing Decisions seam 2).

The expected values are known answers computed once with pycognito's
independent implementation of the same Cognito SRP variant, from the inputs
below; they are literals here so the suite does not depend on pycognito.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

import aiorinnai
from aiorinnai.srp import _N, SrpSession, secret_hash, timestamp

POOL_NAME = "OcwpRQbMM"
CLIENT_ID = "42iagb39nn9vukjmphb9tda8g8"
CLIENT_SECRET = "1qr15pqvv1plh1i318nbi8s8rahcd9ghdv79dhhgsv9mrj3hklmk"  # noqa: S105  # the app's public client secret

RANDOM = bytes(range(1, 129))
USER_ID = "0f3c1a2b-4d5e-6f70-8192-a3b4c5d6e7f8"
PASSWORD = "correct horse battery staple"  # noqa: S105  # a test vector, not a credential
SALT = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
SECRET_BLOCK = "b3BhcXVlIHNlY3JldCBibG9jayBmcm9tIGNvZ25pdG8="  # noqa: S105  # a test vector
TIMESTAMP = "Mon Jan 5 07:08:09 UTC 2026"
A_HEX = (
    "ce00119aff3d209146734fd8a5754ea0972b6e30ad843f288552a8bb40c4ae757aef4cc842bb"
    "79dc35cf9439dd1d63bba10ef1c877282221c9f441fae286ddb0537d364de9bb37f0d5255166"
    "05574ad06bc7918e4cd4e309ad5531b6c4e9b8361a09ad02bd307ab434f5e521c4f733aa507f"
    "8fde534e6c8cdfc7695f4ab19c533be45581df6ce0ad63f91e1a95699dbfedf73576caa59890"
    "de50861614a0dd4cc3177c64302fb1520b8b0f00d0fb8acee6de2e3431e1b8878bcfb5763beb"
    "da1cd408f5febc6d7578c0f781253fafc5092bbbf5d2435524d9785f03fca3b548b45eb7d04e"
    "12e387dd5904e07f770324a89dc76d554130b7ddced7a95f5b5213e74d0173ca4bddd7e31858"
    "b39ef4753897c96ef109497bd7c570a177ea05da873be036d2c1235e614e9c2f2ffd1deaed22"
    "80cae326413d8acf7e99a7f81e3113a057aa72f0650b6abf79f08d302966470a380236bca2e9"
    "a0ed56303c2342aff22e2214fffefa9049c5af9b4446a4166c3a723051b7cd1cb6eb93a6d3b4"
    "7f9ea1ee"
)
B_HEX = (
    "6b5aa88073eeff175620108266b265bf0377b8257fc349680a229a87abe21df12b03adba5a72"
    "54edbe57fd86a51602d33054c5513103331debc24c2eb62ccbe4d28ead2b6151c699a1b9b3db"
    "320e2fb66dab22a221176ab7c546618bd17e58d73a69abe2ee6cf69590a0b5891033cc060583"
    "20a3f5fe70569a2d54a095f7fd2ad1c7e4f0723f92fd85d6afd7b65d1ff402ec129233cea92d"
    "c94af43aebacb61494d54e37dd3b87a795c131765892f8ac22e8214cc4f43e00d712ea4a6cde"
    "0b4b10eb75cbf6e12ce095d5da813145dcff86a3b81b5c88c060cfa4bf0cb89af861752aa244"
    "ff206afb996e8c35f7cb486240c91455449d299699d741171a5d7daa45e0151b1563bd5758ad"
    "bb5448c93772b4f5d563b8479a235ee640b06218c74495414d429e4d6d1d2fe6b3296097268b"
    "a87356371b6a3795fc6af2f39427453779b405f9748d90f42ec090f0b5304787e8bb0a6bb340"
    "5c6f951251c134e5d9b0888db473f14a45bfa0e94884e1beb4d4e2d608aea3b51b7f612667b3"
    "72bdbe93"
)
SIGNATURE = "iewduYAr827MnIGLdjU9CE6RqZw/vQDhxU8anr4ibwI="
SIGNATURE_F0 = "WXip6jY2DQb9p+mhjIm1Lxr65/lYHwF8dn5TebCAEUo="


def fixed_random(size: int) -> bytes:
    assert size == len(RANDOM)
    return RANDOM


def session() -> SrpSession:
    return SrpSession(POOL_NAME, random_bytes=fixed_random)


def test_the_public_value_matches_the_known_answer() -> None:
    assert session().a_hex == A_HEX


def test_the_signature_matches_the_known_answer() -> None:
    signature = session().signature(
        user_id=USER_ID,
        password=PASSWORD,
        salt_hex=SALT,
        b_hex=B_HEX,
        secret_block=SECRET_BLOCK,
        timestamp=TIMESTAMP,
    )

    assert signature == SIGNATURE


def test_a_wrong_password_gives_another_signature() -> None:
    signature = session().signature(
        user_id=USER_ID,
        password="wrong",  # noqa: S106  # a test value
        salt_hex=SALT,
        b_hex=B_HEX,
        secret_block=SECRET_BLOCK,
        timestamp=TIMESTAMP,
    )

    assert signature != SIGNATURE


@pytest.mark.parametrize("b_hex", ["0", f"{_N:x}", f"{2 * _N:x}"])
def test_a_server_value_that_is_zero_modulo_n_is_refused(b_hex: str) -> None:
    with pytest.raises(aiorinnai.RinnaiApiError):
        session().signature(
            user_id=USER_ID,
            password=PASSWORD,
            salt_hex=SALT,
            b_hex=b_hex,
            secret_block=SECRET_BLOCK,
            timestamp=TIMESTAMP,
        )


@pytest.mark.parametrize(
    ("salt_hex", "b_hex", "secret_block"),
    [
        ("not hex", "ab", SECRET_BLOCK),
        ("", "ab", SECRET_BLOCK),
        (SALT, "-5", SECRET_BLOCK),
        (SALT, "0xab", SECRET_BLOCK),
        ("+ab", "ab", SECRET_BLOCK),
        (SALT, " ab", SECRET_BLOCK),
        (SALT, "not hex", SECRET_BLOCK),
        (SALT, "ab", "not base64!"),
    ],
)
def test_a_malformed_challenge_is_an_api_error(
    salt_hex: str, b_hex: str, secret_block: str
) -> None:
    with pytest.raises(aiorinnai.RinnaiApiError):
        session().signature(
            user_id=USER_ID,
            password=PASSWORD,
            salt_hex=salt_hex,
            b_hex=b_hex,
            secret_block=secret_block,
            timestamp=TIMESTAMP,
        )


def test_an_uppercase_salt_signs_as_lowercase() -> None:
    signature = session().signature(
        user_id=USER_ID,
        password=PASSWORD,
        salt_hex=SALT.upper(),
        b_hex=B_HEX,
        secret_block=SECRET_BLOCK,
        timestamp=TIMESTAMP,
    )

    assert signature == SIGNATURE


def test_a_salt_with_a_high_first_digit_is_padded_as_aws_pads_it() -> None:
    """Known answer from pycognito for the salt "f0" (padded to "00f0")."""
    signature = session().signature(
        user_id=USER_ID,
        password=PASSWORD,
        salt_hex="F0",
        b_hex=B_HEX,
        secret_block=SECRET_BLOCK,
        timestamp=TIMESTAMP,
    )

    assert signature == SIGNATURE_F0


def test_the_salt_is_padded_as_a_number_as_amplify_pads_it() -> None:
    """Amplify reads SALT as an integer, so leading zero bytes do not count."""

    def sign(salt_hex: str) -> str:
        return session().signature(
            user_id=USER_ID,
            password=PASSWORD,
            salt_hex=salt_hex,
            b_hex=B_HEX,
            secret_block=SECRET_BLOCK,
            timestamp=TIMESTAMP,
        )

    assert sign("0012ab") == sign("12ab")
    # pycognito's known answer for the salt "0abc", the padded form of "abc".
    assert sign("abc") == "CVW5VkNSIHFthg/qbTBIeRMbjMdttiAhZYLnrg4W3q4="
    assert sign("00" + SALT) == SIGNATURE


@pytest.mark.parametrize(
    ("b_hex", "secret_block"),
    [("zz-srp-b-value", SECRET_BLOCK), (B_HEX, "zz-secret-block!")],
)
def test_a_malformed_challenge_never_shows_its_input(
    b_hex: str, secret_block: str
) -> None:
    with pytest.raises(aiorinnai.RinnaiApiError) as caught:
        session().signature(
            user_id=USER_ID,
            password=PASSWORD,
            salt_hex=SALT,
            b_hex=b_hex,
            secret_block=secret_block,
            timestamp=TIMESTAMP,
        )

    assert caught.value.__cause__ is None
    shown = caught.value.__context__ if not caught.value.__suppress_context__ else None
    for text in (str(caught.value), repr(shown)):
        assert "zz-" not in text


def test_each_session_draws_its_own_random_value() -> None:
    assert SrpSession(POOL_NAME).a_hex != SrpSession(POOL_NAME).a_hex


def test_the_secret_hash_matches_the_known_answers() -> None:
    assert (
        secret_hash("someone@example.com", CLIENT_ID, CLIENT_SECRET)
        == "3FLhxCLwYyeFpReB2z2YvQgTF72exN14qdGwBBIwTY4="
    )
    assert (
        secret_hash(USER_ID, CLIENT_ID, CLIENT_SECRET)
        == "6MF99IS9H0sagtzfcVDKJFNGK8KrkjkVA+v/XG4yuNs="
    )


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (datetime(2026, 1, 5, 7, 8, 9, tzinfo=UTC), "Mon Jan 5 07:08:09 UTC 2026"),
        (datetime(2026, 12, 29, 23, 0, 0, tzinfo=UTC), "Tue Dec 29 23:00:00 UTC 2026"),
    ],
)
def test_the_timestamp_has_cognitos_format(moment: datetime, expected: str) -> None:
    assert timestamp(moment) == expected


@given(st.datetimes(timezones=st.just(UTC)))
def test_the_timestamp_never_pads_the_day(moment: datetime) -> None:
    """Invariant: the day of the month has no leading zero, as Cognito expects."""
    day = timestamp(moment).split(" ")[2]
    assert day == str(moment.day)


def test_the_repr_shows_no_ephemeral() -> None:
    srp = session()

    assert srp.a_hex[:16] not in repr(srp)
    assert str(int.from_bytes(RANDOM, "big"))[:16] not in repr(srp)
