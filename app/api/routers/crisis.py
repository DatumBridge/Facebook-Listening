from fastapi import APIRouter, HTTPException
from schemas.social import CrisisMonitorRequest, PeriodicMonitorRequest

router = APIRouter(prefix="/crisis", tags=["Crisis Management"])

_crisis_agent = None
_periodic_monitor = None

def get_crisis_agent():
    global _crisis_agent
    if _crisis_agent is None:
        try:
            from agents.crisis_agent import CrisisManagementAgent
            _crisis_agent = CrisisManagementAgent()
        except ImportError as e:
            raise HTTPException(status_code=503, detail=f"Crisis Agent unavailable: {str(e)}")
        except Exception as e:
             raise HTTPException(status_code=500, detail=f"Failed to initialize Crisis Agent: {str(e)}")
    return _crisis_agent

def get_periodic_monitor():
    global _periodic_monitor, _crisis_agent
    if _periodic_monitor is None:
        try:
            from agents.crisis_agent import PeriodicCrisisMonitor
            _periodic_monitor = PeriodicCrisisMonitor(get_crisis_agent())
        except Exception as e:
             raise HTTPException(status_code=503, detail=f"Periodic Monitor unavailable: {str(e)}")
    return _periodic_monitor

@router.post("/monitor")
async def monitor_crisis(request: CrisisMonitorRequest):
    agent = get_crisis_agent()
    try:
        agent.negative_threshold = request.negative_threshold
        return agent.monitor_keyword(
            keyword=request.keyword,
            sources=request.sources,
            scan_limit=request.scan_limit
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/monitor/{keyword}")
async def monitor_crisis_get(keyword: str, sources: str = "web,facebook", scan_limit: int = 20):
    agent = get_crisis_agent()
    try:
        return agent.monitor_keyword(
            keyword=keyword,
            sources=[s.strip() for s in sources.split(",")],
            scan_limit=scan_limit
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/periodic/start")
async def start_periodic_monitoring(request: PeriodicMonitorRequest):
    monitor = get_periodic_monitor()
    try:
        monitor.start(
            keywords=request.keywords,
            interval_minutes=request.interval_minutes,
            sources=request.sources
        )
        return {"status": "started", "keywords": request.keywords}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/periodic/stop")
async def stop_periodic_monitoring():
    monitor = get_periodic_monitor()
    try:
        monitor.stop()
        return {"status": "stopped"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/history")
async def get_crisis_history():
    agent = get_crisis_agent()
    try:
        return {"status": "success", "history": agent.get_monitoring_history()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
