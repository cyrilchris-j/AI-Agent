"""Tests are isolated from model credentials, review tokens and local investigation history."""
import os
os.environ['LLM_PROVIDER'] = 'mock'
os.environ['APPROVAL_API_TOKEN'] = ''
os.environ['DATABASE_URL'] = 'sqlite://'
