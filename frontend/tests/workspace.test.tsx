import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,within,waitFor} from '@testing-library/react'
import App from '../src/workspace'
import {Grid} from '../src/ui'
const stamp='2026-01-01T00:00:00Z'
const obs=(data:unknown)=>({availability:'available',configured:true,updated_at:stamp,data,reason:'fixture'})
const record={id:'fixture-id',resource:'lab-release',timestamp:stamp,status:'observed',source:'fixture',metadata:{}}
const fixture:Record<string,unknown>={
 '/api/health':{status:'healthy'},'/readyz':{status:'ready'},'/api/version':{version:'2.3.4',commit:'abcdef0'},
 '/api/services':[{id:'fixture-service',status:'available',updated_at:stamp,reason:'Fixture ready'}],
 '/api/nomad/workloads':obs({nodes:[{id:'n1',name:'resilience-nomad-lab',datacenter:'dc1',status:'ready',eligibility:'eligible'}],jobs:[{id:'resilience-cd-backend',type:'service',status:'running'}],allocations:[{id:'alloc1',job_id:'resilience-cd-backend',task_group:'backend',client_status:'running',desired_status:'run',node_name:'resilience-nomad-lab'}],services:['resilience-cd-backend']}),
 '/api/pipelines':obs({builds:[{number:19,status:'SUCCESS',duration_seconds:42,revision:'abcdef0',state_string:'build successful'}],latest:{number:19,status:'SUCCESS',steps:[{number:1,name:'checkout',status:'SUCCESS'}]}}),
 '/api/security/latest':obs({latest:{build:'build-19',aggregate:{decision:'APPROVED'},findings:[{image:'backend',severity:'Medium',vulnerability_id:'fixture-vuln',package:'test',version:'1.0'}]},baseline_build6:{backend:{blocking_count:90},frontend:{blocking_count:94}}}),
 '/api/registry/latest':obs({endpoint:'https://127.0.0.1:5000',repositories:{},approved_releases:[{buildnumber:19,release_status:'PUBLISHED',revision:'abcdef0',backend:{manifest_digest:'sha256:aaa'},frontend:{manifest_digest:'sha256:bbb'}}],latest_deployed:{buildnumber:19,revision:'abcdef0'}}),
 '/api/monitoring/summary':{availability:'not_configured',reason:'Fixture configuration missing',data:null},
 '/api/incidents':[record],'/api/deployments':[record]}
let fetcher:ReturnType<typeof vi.fn>
beforeEach(()=>{localStorage.clear();location.hash='';fetcher=vi.fn(async(path:string)=>({ok:true,json:async()=>fixture[path]}));vi.stubGlobal('fetch',fetcher);HTMLDialogElement.prototype.showModal=function(){this.open=true}})
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it.each([['Overview','2.3.4'],['Services','Fixture ready'],['Workloads','resilience-cd-backend'],['Pipelines','SUCCESS'],['Deployments','sha256:aaa'],['Security','fixture-vuln'],['Monitoring','Monitoring integration not configured.'],['Incidents','lab-release'],['Recovery Lab','Allocation replacement'],['Settings','Refresh interval']])('%s renders its actual contract',async(page,expected)=>{
 render(<App/>);fireEvent.click(within(screen.getByRole('navigation')).getByRole('button',{name:page,exact:true}))
 expect(await screen.findByRole('heading',{level:1,name:page})).toBeTruthy()
 expect((await screen.findAllByText(expected,{exact:false})).length).toBeGreaterThan(0)
 if(page==='Recovery Lab')expect(screen.queryByRole('button',{name:/execute|delete pod|run experiment/i})).toBeNull()
})
it('supports keyboard navigation and persists theme',async()=>{
 const view=render(<App/>);await screen.findByText('Connected')
 fireEvent.click(screen.getByLabelText('Switch theme'));view.unmount();render(<App/>)
 expect(document.documentElement.dataset.theme).toBe('light')
 fireEvent.keyDown(window,{ctrlKey:true,key:'k'});const input=screen.getByLabelText('Find a page')
 fireEvent.change(input,{target:{value:'Security'}});fireEvent.keyDown(input,{key:'Enter'})
 expect(await screen.findByText('fixture-vuln')).toBeTruthy()
})
it('shows loading, retains stale records and recovers on refresh',async()=>{
 render(<App/>);expect(screen.getAllByText('Loading observation…').length).toBeGreaterThan(0)
 await screen.findByText('Connected');await screen.findByText('Fixture-service')
 fetcher.mockRejectedValue(new Error('fixture outage'));fireEvent.click(screen.getByRole('button',{name:'Refresh'}))
 expect((await screen.findByRole('alert')).textContent).toContain('disconnected')
 expect(screen.getAllByText(/Stale observation/).length).toBeGreaterThan(0)
 fetcher.mockImplementation(async(path:string)=>({ok:true,json:async()=>fixture[path]}))
 fireEvent.click(screen.getByRole('button',{name:'Refresh'}));await waitFor(()=>expect(screen.queryByRole('alert')).toBeNull())
})
it('sorts, filters, inspects and handles empty matches',()=>{
 render(<Grid rows={[{name:'zeta'},{name:'alpha'}]} columns={['name']}/>)
 fireEvent.click(screen.getByRole('button',{name:'Name'}));expect(screen.getAllByRole('row')[1].textContent).toContain('alpha')
 fireEvent.click(screen.getByLabelText('Inspect alpha'));expect(screen.getByRole('dialog')).toBeTruthy()
 fireEvent.click(screen.getByLabelText('Close'));fireEvent.change(screen.getByLabelText('Search records'),{target:{value:'missing'}})
 expect(screen.getByText('No matching records')).toBeTruthy()
})
