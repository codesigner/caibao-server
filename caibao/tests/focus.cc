// Host adapter for the firmware's actual state machine. Time is frozen at t=0.
#include <iostream>
#include <string>
#include "focus/timer.h"

int main() {
    caibao::FocusTimer timer;
    std::string action;
    while (std::cin >> action) {
        bool ok = true;
        if (action == "start") {
            caibao::FocusPlan plan;
            if (!(std::cin >> plan.minutes >> plan.rounds >> plan.short_break >> plan.long_break))
                return 1;
            ok = timer.Start(0, plan);
        } else if (action == "pause") {
            ok = timer.Pause(0);
        } else if (action == "resume") {
            ok = timer.Resume(0);
        } else if (action == "stop") {
            timer.Stop();
        } else if (action != "status") {
            return 1;
        }
        if (!ok)
            std::cout << "error 已有任务或参数无效";
        else if (!timer.active())
            std::cout << "没有进行中的番茄钟";
        else
            std::cout << (timer.paused() ? "已暂停 " : "") << "专注 1/" << timer.plan().rounds
                      << " " << timer.Remaining(0) / 60000 << ":00";
        std::cout << std::endl;
    }
}
