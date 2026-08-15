"""Google Docs ingestion module for capturing document content."""

import logging
from typing import List, Optional
from datetime import datetime
from google.oauth2.credentials import Credentials
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import config
from models.decision import Document, SourceType

logger = logging.getLogger(__name__)


class GoogleDocsIngester:
    """Ingests content from Google Docs for decision extraction."""
    
    def __init__(self):
        if not config.is_google_docs_enabled:
            logger.warning("Google Docs integration is not configured. Skipping Google Docs ingester initialization.")
            self.docs_service = None
            return
        
        try:
            # Load credentials from service account file
            credentials = service_account.Credentials.from_service_account_file(
                config.google_credentials_path,
                scopes=['https://www.googleapis.com/auth/documents.readonly',
                       'https://www.googleapis.com/auth/drive.readonly']
            )
            
            self.docs_service = build('docs', 'v1', credentials=credentials)
            self.drive_service = build('drive', 'v3', credentials=credentials)
            
            logger.info("Google Docs ingester initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Google Docs ingester: {e}")
            self.docs_service = None
            self.drive_service = None
    
    async def fetch_document_content(self, doc_id: str) -> Optional[str]:
        """Fetch the full content of a Google Doc."""
        if not self.docs_service:
            return None
        
        try:
            doc = self.docs_service.documents().get(documentId=doc_id).execute()
            title = doc.get('title', 'Untitled')
            
            # Extract text content from paragraphs
            content_parts = [f"Title: {title}\n\n"]
            
            for element in doc.get('body', {}).get('content', []):
                if 'paragraph' in element:
                    paragraph = element['paragraph']
                    text = ''
                    for run in paragraph.get('elements', []):
                        text += run.get('textRun', {}).get('content', '')
                    content_parts.append(text)
            
            content = ''.join(content_parts)
            logger.info(f"Fetched Google Doc {doc_id}: {len(content)} characters")
            return content
            
        except HttpError as error:
            logger.error(f"An error occurred fetching document {doc_id}: {error}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error fetching document {doc_id}: {e}")
            return None
    
    async def list_documents_in_folder(self, folder_id: str) -> List[dict]:
        """List all Google Docs in a specific Drive folder."""
        if not self.drive_service:
            return []
        
        documents = []
        try:
            query = f"'{folder_id}' in parents and mimeType='application/vnd.google-apps.document' and trashed=false"
            
            page_token = None
            while True:
                results = self.drive_service.files().list(
                    q=query,
                    pageSize=100,
                    fields="nextPageToken, files(id, name, modifiedTime, owners)",
                    pageToken=page_token
                ).execute()
                
                items = results.get('files', [])
                documents.extend(items)
                
                page_token = results.get('nextPageToken', None)
                if page_token is None:
                    break
            
            logger.info(f"Found {len(documents)} Google Docs in folder {folder_id}")
            return documents
            
        except HttpError as error:
            logger.error(f"An error occurred listing documents: {error}")
            return []
        except Exception as e:
            logger.error(f"Unexpected error listing documents: {e}")
            return []
    
    async def ingest_folder(self, folder_id: str, limit: int = 50) -> List[Document]:
        """Ingest all Google Docs from a folder."""
        documents = []
        
        doc_list = await self.list_documents_in_folder(folder_id)
        
        # Process up to limit documents
        for doc_info in doc_list[:limit]:
            doc_id = doc_info['id']
            content = await self.fetch_document_content(doc_id)
            
            if content:
                # Create Document object
                doc = Document(
                    id=f"gdoc_{doc_id}",
                    content=content,
                    source_type=SourceType.GOOGLE_DOCS,
                    metadata={
                        "title": doc_info.get('name', 'Untitled'),
                        "owners": [owner.get('displayName', '') for owner in doc_info.get('owners', [])],
                        "modified_time": doc_info.get('modifiedTime'),
                        "folder_id": folder_id
                    },
                    created_at=datetime.utcnow(),
                    updated_at=datetime.fromisoformat(doc_info.get('modifiedTime').replace('Z', '+00:00')) 
                        if doc_info.get('modifiedTime') else datetime.utcnow()
                )
                documents.append(doc)
        
        logger.info(f"Ingested {len(documents)} documents from folder {folder_id}")
        return documents
    
    async def ingest_all_folders(self) -> List[Document]:
        """Ingest documents from all configured folders."""
        all_documents = []
        
        for folder_id in config.google_docs_folder_ids:
            folder_docs = await self.ingest_folder(folder_id.strip())
            all_documents.extend(folder_docs)
        
        logger.info(f"Total documents ingested from all folders: {len(all_documents)}")
        return all_documents


# Global ingester instance
google_docs_ingester = GoogleDocsIngester()
