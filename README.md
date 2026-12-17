# PySideSQL

This is a simple Python desktop project of PostgreSQL database access control example.
This project should be educational content, where everyone can use this source as references to other content
(such as tutorials, cheatsheets, etc.).

## Libraries 

### Utilities

For project managing used [uv](https://github.com/astral-sh/uv) utility version 0.12.8
### Python Packages

* [PySide6](https://pypi.org/project/PySide6/)
* [asyncpg](https://github.com/magicstack/asyncpg)
* [qasync](https://github.com/CabbageDevelopment/qasync/tree/master)

## Setup instructions

### System-wide

Install a `uv` utility into root Python packages base
```sh
pip install uv
```

### Initializing

Clone the project repository:
```sh
git clone https://github.com/ElectroMusicant/PySideSQL
```

Create virtual environment into workspace and update the project's environment:
```sh
uv venv; uv sync
```
