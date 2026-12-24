import logging
import yaml
from scouts import web, rss
from research.qualifier import Qualifier
from research.researcher import research_lead
from core.llm import LLM
from delivery import sheets_client, telegram_client

# Setup logging
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("leadradar")

def load_config():
    with open("config/config.yaml", "r") as f:
        return yaml.safe_load(f)

def run_pipeline():
    config = load_config()
    qualifier = Qualifier(config)
    
    # Context (simplified)
    class Context:
        queries = ["corporate offsite", "new office launch", "team building"]
        since = None # Simplified
    
    ctx = Context()
    
    # 1. Collect
    items = web.collect(config.get("search_limits", {}), ctx)
    items += rss.collect(config.get("search_limits", {}), ctx)
    
    # 2. Filter & Score
    scored_leads = qualifier.filter_and_score(items)
    
    # 3. Research (Top 5)
    final_leads = []
    for item, score_data in scored_leads[:5]:
        research_data = research_lead(item)
        final_leads.append({
            "item": item,
            "score": score_data,
            "research": research_data
        })
        
        # 4. Delivery
        sheets_client.send_to_sheets(f"Lead: {item.title}, Score: {score_data.score}")
        
    # 5. Telegram Digest
    telegram_client.send_digest([{"title": l["item"].title, "score": l["score"].score} for l in final_leads])

if __name__ == "__main__":
    run_pipeline()
