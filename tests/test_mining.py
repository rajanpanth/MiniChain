"""Mining must not drop a transaction whose nonce is still in the future."""

import json
import os
import sys
import time

import pytest
from nacl.encoding import HexEncoder
from nacl.signing import SigningKey

from minichain.chain import Blockchain
from minichain.mempool import Mempool
from minichain.transaction import Transaction

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from main import mine_and_process_block


@pytest.fixture
def funded_chain(tmp_path):
    sk = SigningKey.generate()
    pk = sk.verify_key.encode(encoder=HexEncoder).decode()
    path = tmp_path / "genesis.json"
    path.write_text(
        json.dumps(
            {
                "timestamp": int(time.time()),
                "target": int("F" * 64, 16),
                "alloc": {pk: {"balance": 1000}},
            }
        ),
        encoding="utf-8",
    )
    return Blockchain(genesis_path=str(path)), sk, pk


def _tx(sk, sender, nonce, amount=10):
    tx = Transaction(
        sender=sender,
        receiver="b" * 64,
        amount=amount,
        nonce=nonce,
        gas_limit=1,
        fee_per_gas=1,
    )
    tx.sign(sk)
    return tx


def test_mining_keeps_a_transaction_with_a_future_nonce(funded_chain):
    chain, sk, pk = funded_chain
    pool = Mempool()
    future = _tx(sk, pk, nonce=1)

    assert pool.add_transaction(future) is True

    mined = mine_and_process_block(chain, pool, pk)

    assert mined is not None
    assert mined.transactions == ()
    assert chain.state.get_account(pk)["nonce"] == 0
    pending = pool.get_transactions_for_block()
    assert [tx.tx_id for tx in pending] == [future.tx_id]


def test_mining_includes_a_future_nonce_once_the_gap_is_in_the_mempool(funded_chain):
    chain, sk, pk = funded_chain
    pool = Mempool()
    future = _tx(sk, pk, nonce=1, amount=11)
    current = _tx(sk, pk, nonce=0, amount=10)

    assert pool.add_transaction(future) is True
    assert pool.add_transaction(current) is True

    mined = mine_and_process_block(chain, pool, pk)

    assert mined is not None
    assert [tx.nonce for tx in mined.transactions] == [0, 1]
    assert len(pool) == 0
    assert chain.state.get_account(pk)["nonce"] == 2


def test_mining_drops_a_nonce_that_was_already_used(funded_chain):
    chain, sk, pk = funded_chain
    pool = Mempool()
    assert pool.add_transaction(_tx(sk, pk, nonce=0)) is True
    assert mine_and_process_block(chain, pool, pk) is not None
    assert len(pool) == 0

    assert pool.add_transaction(_tx(sk, pk, nonce=0, amount=12)) is True
    assert mine_and_process_block(chain, pool, pk) is not None
    assert len(pool) == 0
    assert chain.state.get_account(pk)["nonce"] == 1
