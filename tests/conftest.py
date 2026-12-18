from pytest import mark


def pytest_addoption(parser):
    parser.addoption(
        '--online',
        action='store_true',
        help='Run tests that require internet access',
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption('--online'):
        return

    skip_online = mark.skip(reason='requires --online')

    for item in items:
        if 'online' in item.keywords:
            item.add_marker(skip_online)
