// Run variable-length peer stimuli at the real system clock. No DUT internals.
#include "Vtt_um_shadow30812_pex.h"
#include <iostream>
#include <string>
#include <cstdint>
#include <stdexcept>
using namespace std;
Vtt_um_shadow30812_pex chip;
uint64_t ticks;
int prev_oe=0, peer=253;
void step(int n, int ui=2) {
    chip.ui_in=ui;
    for(int i=0;i<n;i++){
        int oe=chip.uio_oe;
        if (chip.rst_n && ((oe & ~1) || (oe & chip.uio_out))) throw runtime_error("unexpected pad drive");
        if(oe!=prev_oe){cout<<"edge "<<ticks<<" "<<oe<<"\n"; prev_oe=oe;}
        chip.uio_in=peer & ~oe;
        chip.clk=0; chip.eval(); chip.clk=1; chip.eval(); ++ticks;
    }
}
int main(){
    chip.ena=1; chip.rst_n=0; step(32); chip.rst_n=1;step(32);
    string cmd;
    while(cin>>cmd){
        if(cmd=="spi"){
            string hex;cin>>hex;
            step(8,0);
            for(size_t i=0;i<hex.size();i+=2){
                int v=stoi(hex.substr(i,2),nullptr,16);
                for(int j=7;j>=0;--j){int b=((v>>j)&1)<<2; step(8,b);step(8,b|1);step(8,b);}
            }
            step(16);
        } else if(cmd=="pin"){int n;cin>>peer>>n;step(n);}
        else if(cmd=="mark"){cout<<"mark "<<ticks<<"\n";}
        else throw runtime_error(cmd);
    }
}
